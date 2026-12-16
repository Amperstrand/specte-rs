use super::*;
use alloc::vec::Vec;

mod limits;
mod receiver;
mod sender;

fn ready(writes: &[&[u8]]) -> Option<Vec<u8>> {
    let mut receiver = Legacy::new();
    let mut line = None;
    for write in writes {
        assert!(
            line.is_none(),
            "a line was ready before the last write: {line:?}"
        );
        line = receiver.push(write);
    }
    line
}

/// The legacy's receiver, with no limit, read as the tests of its rule always have: a
/// command, or nothing. (The limit is [`Receiver::with_limit`], tested apart.)
struct Legacy(Receiver);

impl Legacy {
    fn new() -> Legacy {
        Legacy(Receiver::new())
    }

    fn push(&mut self, read: &[u8]) -> Option<Vec<u8>> {
        match self.0.push(read) {
            Taken::Nothing => None,
            Taken::Command(command) => Some(command),
            Taken::TooLong => panic!("the legacy's receiver has no limit"),
        }
    }
}

fn sent(answer: impl Fn(&mut Sender<'_>)) -> Written {
    let mut written = Written::default();
    answer(&mut Sender::new(&mut written));
    written
}
