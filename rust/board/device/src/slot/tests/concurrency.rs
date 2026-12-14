use super::*;
use std::sync::{Arc, Condvar, Mutex};
use std::thread;

#[test]
fn concurrent_thread_acts_as_interrupt_worker() {
    #[derive(Clone)]
    struct MtShared {
        mailbox: Arc<Mutex<Mailbox>>,
        req_cv: Arc<(Mutex<bool>, Condvar)>,
        done_cv: Arc<(Mutex<bool>, Condvar)>,
    }

    impl Shared for MtShared {
        fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R {
            let mut guard = self.mailbox.lock().unwrap();
            f(&mut guard)
        }
    }

    struct MtHost {
        shared: MtShared,
        started: std::time::Instant,
    }

    impl Host for MtHost {
        fn present(&self) -> bool {
            true
        }

        fn now_us(&self) -> u64 {
            self.started.elapsed().as_micros() as u64
        }

        fn wake_worker(&self) {
            let (lock, cv) = &*self.shared.req_cv;
            *lock.lock().unwrap() = true;
            cv.notify_one();
        }

        fn wait(&self) {
            let (lock, cv) = &*self.shared.done_cv;
            let guard = lock.lock().unwrap();
            let _ = cv
                .wait_timeout(guard, std::time::Duration::from_millis(5))
                .unwrap();
        }
    }

    let shared = MtShared {
        mailbox: Arc::new(Mutex::new(Mailbox::new())),
        req_cv: Arc::new((Mutex::new(false), Condvar::new())),
        done_cv: Arc::new((Mutex::new(false), Condvar::new())),
    };
    let worker_shared = shared.clone();
    let stop = Arc::new(Mutex::new(false));
    let stop_w = stop.clone();

    let handle = thread::spawn(move || {
        let worker = Worker::new(worker_shared.clone());
        let mut stored = [0u8; BLOCK_BYTES];
        loop {
            {
                let (lock, cv) = &*worker_shared.req_cv;
                let mut flag = lock.lock().unwrap();
                while !*flag && !*stop_w.lock().unwrap() {
                    flag = cv.wait(flag).unwrap();
                }
                *flag = false;
            }
            let mut wbuf = [0u8; BLOCK_BYTES];
            while let Some(job) = worker.take(&mut wbuf) {
                match job.request {
                    Request::Acquire => {
                        worker.finish(job.id, Reply::Acquired { blocks: 64 }, None);
                    }
                    Request::Write { .. } => {
                        stored = wbuf;
                        worker.finish(job.id, Reply::Ok, None);
                    }
                    Request::Read { .. } => {
                        worker.finish(job.id, Reply::ReadOk, Some(&stored));
                    }
                    Request::Release => {
                        worker.finish(job.id, Reply::Ok, None);
                    }
                }
                let (lock, cv) = &*worker_shared.done_cv;
                *lock.lock().unwrap() = true;
                cv.notify_one();
            }
            if *stop_w.lock().unwrap() {
                break;
            }
        }
    });

    let host = MtHost {
        shared: shared.clone(),
        started: std::time::Instant::now(),
    };
    let mut client = Client::new(shared.clone(), host).with_timeouts(2_000_000, 2_000_000);
    assert_eq!(client.acquire(), Ok(64));
    let mut pat = [0u8; BLOCK_BYTES];
    for (i, b) in pat.iter_mut().enumerate() {
        *b = (i % 251) as u8;
    }
    assert_eq!(client.write(2, &pat), Ok(()));
    let mut back = [0u8; BLOCK_BYTES];
    assert_eq!(client.read(2, &mut back), Ok(()));
    assert_eq!(back, pat);
    client.release();

    *stop.lock().unwrap() = true;
    let (lock, cv) = &*shared.req_cv;
    *lock.lock().unwrap() = true;
    cv.notify_one();
    handle.join().unwrap();
}
