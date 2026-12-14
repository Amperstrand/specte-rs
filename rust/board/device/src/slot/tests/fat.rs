use super::*;
use std::sync::{Arc, Mutex};

#[test]
fn fat_over_client_respects_present_and_propagates_driver_error() {
    use core::sync::atomic::{AtomicBool, AtomicU32, Ordering};
    use specte_card::{BlockDevice, Fat};
    use specte_model::{Storage, StorageError};

    #[derive(Clone)]
    struct SendShared(Arc<Mutex<Mailbox>>);

    impl Shared for SendShared {
        fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R {
            let mut guard = self.0.lock().unwrap();
            f(&mut guard)
        }
    }

    struct SendHost {
        present: Arc<AtomicBool>,
        wakes: Arc<AtomicU32>,
        on_wake: Box<dyn Fn() + Send>,
    }

    impl Host for SendHost {
        fn present(&self) -> bool {
            self.present.load(Ordering::Relaxed)
        }

        fn now_us(&self) -> u64 {
            0
        }

        fn wake_worker(&self) {
            self.wakes.fetch_add(1, Ordering::Relaxed);
            (self.on_wake)();
        }

        fn wait(&self) {}
    }

    struct Adapter(Client<SendShared, SendHost>);

    impl BlockDevice for Adapter {
        type Error = SlotError;

        fn present(&mut self) -> bool {
            self.0.present()
        }

        fn acquire(&mut self) -> Result<(), Self::Error> {
            self.0.acquire().map(|_| ())
        }

        fn release(&mut self) {
            self.0.release();
        }

        fn block_size(&self) -> u32 {
            BLOCK_BYTES as u32
        }

        fn blocks(&mut self) -> Result<u64, Self::Error> {
            self.0.blocks()
        }

        fn read(&mut self, block: u64, into: &mut [u8]) -> Result<(), Self::Error> {
            self.0.read(block, into)
        }

        fn write(&mut self, block: u64, from: &[u8]) -> Result<(), Self::Error> {
            self.0.write(block, from)
        }
    }

    let shared = SendShared(Arc::new(Mutex::new(Mailbox::new())));
    let wakes = Arc::new(AtomicU32::new(0));
    let host = SendHost {
        present: Arc::new(AtomicBool::new(false)),
        wakes: wakes.clone(),
        on_wake: Box::new(|| {}),
    };
    let mut fat = Fat::new(Adapter(Client::new(shared, host)));
    assert!(!fat.present());
    assert_eq!(fat.list(), Err(StorageError::Absent));
    assert_eq!(fat.write("a.txt", b"hi"), Err(StorageError::Absent));
    assert_eq!(wakes.load(Ordering::Relaxed), 0);

    let shared2 = SendShared(Arc::new(Mutex::new(Mailbox::new())));
    let worker2 = Worker::new(shared2.clone());
    let host2 = SendHost {
        present: Arc::new(AtomicBool::new(true)),
        wakes: Arc::new(AtomicU32::new(0)),
        on_wake: Box::new(move || {
            let mut wbuf = [0u8; BLOCK_BYTES];
            if let Some(job) = worker2.take(&mut wbuf) {
                match job.request {
                    Request::Acquire => {
                        worker2.finish(
                            job.id,
                            Reply::Err(SlotError::Driver(DriverError::Crc)),
                            None,
                        );
                    }
                    Request::Release => {
                        worker2.finish(job.id, Reply::Ok, None);
                    }
                    _ => unreachable!(),
                }
            }
        }),
    };
    let mut fat2 = Fat::new(Adapter(Client::new(shared2, host2)));
    assert!(fat2.present());
    assert!(matches!(
        fat2.write("a.txt", b"hi"),
        Err(StorageError::Failed(_))
    ));
}
