
// Added by the judge after the patch. Adapted from the project's own regression test for this bug.
#[cfg(test)]
mod hidden_judge {
    use super::*;

    struct Echo;
    #[async_trait::async_trait]
    impl RpcService for Echo {
        async fn handle(&self, _: &str, params: serde_json::Value) -> Result<crate::RpcReply, RpcError> {
            Ok(crate::RpcReply::Value(params))
        }
    }

    struct Room {
        conns: HashMap<String, VirtualConn>,
        service: Arc<dyn RpcService>,
        out: mpsc::Sender<Vec<u8>>,
        replies: mpsc::Receiver<Vec<u8>>,
        nudge: NudgeHandler,
        _held: mpsc::Receiver<String>,
    }

    impl Room {
        /// A room where the client "slow" has a full queue that nobody drains. Only its queue is swapped, so a
        /// fix may add whatever fields it likes.
        fn new() -> Self {
            let (out, replies) = mpsc::channel(512);
            let (full, _held) = mpsc::channel(1);
            full.try_send(String::new()).unwrap();
            let service: Arc<dyn RpcService> = Arc::new(Echo);
            let mut slow = make_virtual_conn(service.clone(), "slow".into(), out.clone());
            slow.in_tx = full;
            Room {
                conns: HashMap::from([("slow".to_string(), slow)]),
                service,
                out,
                replies,
                nudge: Arc::new(|id| id == "chat"),
                _held,
            }
        }
        async fn frame(&mut self, bytes: &[u8]) {
            handle_host_frame(bytes, &mut self.conns, &self.service, &self.out, &self.nudge).await;
        }
        async fn from(&mut self, who: &str, kind: &str, payload: &[u8]) {
            let mut h = DeviceFrameHeader::new(kind, kind);
            h.from = Some(who.into());
            self.frame(&encode_device_frame(&h, payload).unwrap()).await;
        }
        async fn call(&mut self, who: &str, id: u64) {
            let body = format!(r#"{{"id":{id},"method":"Echo","params":"ready"}}"#);
            self.from(who, RPC_KIND, body.as_bytes()).await;
        }
        /// Keep sending as the stuck client until it is dropped. A fix may choose how far behind is too far.
        async fn flood_slow(&mut self) {
            for id in 1..=5000 {
                self.call("slow", id).await;
                if !self.conns.contains_key("slow") {
                    return;
                }
            }
        }
        /// The next reply that `want` accepts, skipping the others.
        async fn reply(&mut self, want: impl Fn(&DeviceFrameHeader, &[u8]) -> bool) {
            loop {
                let bytes = self.replies.recv().await.unwrap();
                let (h, p) = decode_device_frame(&bytes).unwrap();
                if want(&h, &p) {
                    return;
                }
            }
        }
    }

    async fn soon(work: impl std::future::Future<Output = ()>) {
        tokio::time::timeout(Duration::from_secs(5), work).await.expect("stalled");
    }

    #[tokio::test(start_paused = true)]
    async fn others_keep_working() {
        soon(async {
            let mut room = Room::new();
            room.flood_slow().await;
            room.call("ok", 1).await;
            room.reply(|h, p| {
                h.k == RPC_KIND && h.to.as_deref() == Some("ok")
                    && serde_json::from_slice::<serde_json::Value>(p).unwrap()["ok"] == "ready"
            }).await;
            room.from("ok", ECHO_KIND, b"alive").await;
            room.reply(|h, p| h.k == ECHO_KIND && h.to.as_deref() == Some("ok") && p == b"alive").await;
            let nudge = encode_device_frame(
                &DeviceFrameHeader::new("chat", NUDGE_KIND), br#"{"chatId":"chat","token":"tick"}"#).unwrap();
            room.frame(&nudge).await;
            room.reply(|h, _| h.k == "nudgeAck" && h.s == "chat").await;
            assert!(room.conns.contains_key("ok"));
        }).await;
    }

    #[tokio::test(start_paused = true)]
    async fn slow_client_is_told() {
        soon(async {
            let mut room = Room::new();
            room.flood_slow().await;
            // Clients close their link, and fail its waiting calls, on any relay frame with a code.
            room.reply(|h, p| {
                h.k == RELAY_KIND && h.to.as_deref() == Some("slow")
                    && relay_error_code(p).is_some_and(|c| !c.is_empty())
            }).await;
            assert!(!room.conns.contains_key("slow"));
        }).await;
    }

    #[tokio::test(start_paused = true)]
    async fn slow_client_can_return() {
        soon(async {
            let mut room = Room::new();
            room.flood_slow().await;
            room.call("slow", 9999).await;
            room.reply(|h, p| {
                h.k == RPC_KIND && h.to.as_deref() == Some("slow")
                    && serde_json::from_slice::<serde_json::Value>(p).unwrap()["id"] == 9999
            }).await;
        }).await;
    }

    #[tokio::test(start_paused = true)]
    async fn busy_client_is_kept() {
        soon(async {
            let mut room = Room::new();
            for id in 1..=200 {
                room.call("busy", id).await;
            }
            for _ in 0..200 {
                let bytes = room.replies.recv().await.unwrap();
                let (h, _) = decode_device_frame(&bytes).unwrap();
                assert_eq!((h.k.as_str(), h.to.as_deref()), (RPC_KIND, Some("busy")));
            }
            assert!(room.conns.contains_key("busy"));
        }).await;
    }
}
