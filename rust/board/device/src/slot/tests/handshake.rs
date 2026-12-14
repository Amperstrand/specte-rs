use super::*;
use alloc::collections::BTreeMap;
use alloc::vec::Vec;

#[test]
fn request_is_answered_across_handshake() {
    let shared = LocalShared::new();
    let worker = Worker::new(shared.clone());
    let seen = Rc::new(RefCell::new(Vec::<(u32, Request)>::new()));
    let seen_w = seen.clone();
    let disk = Rc::new(RefCell::new(BTreeMap::<u32, [u8; BLOCK_BYTES]>::new()));
    let disk_w = disk.clone();

    let host = ScriptedHost::new(true, 100).with_on_wake(move || {
        let mut wbuf = [0u8; BLOCK_BYTES];
        if let Some(job) = worker.take(&mut wbuf) {
            seen_w.borrow_mut().push((job.id, job.request));
            match job.request {
                Request::Acquire => {
                    assert!(worker.finish(job.id, Reply::Acquired { blocks: 1024 }, None));
                }
                Request::Release => {
                    assert!(worker.finish(job.id, Reply::Ok, None));
                }
                Request::Write { block } => {
                    disk_w.borrow_mut().insert(block, wbuf);
                    assert!(worker.finish(job.id, Reply::Ok, None));
                }
                Request::Read { block } => {
                    let rbuf = disk_w
                        .borrow()
                        .get(&block)
                        .copied()
                        .unwrap_or([0u8; BLOCK_BYTES]);
                    assert!(worker.finish(job.id, Reply::ReadOk, Some(&rbuf)));
                }
            }
        }
    });

    let mut client = Client::new(shared, host).with_timeouts(10_000, 10_000);
    assert_eq!(client.acquire(), Ok(1024));
    assert_eq!(client.blocks(), Ok(1024));

    let payload = [0xA5u8; BLOCK_BYTES];
    assert_eq!(client.write(7, &payload), Ok(()));

    let mut got = [0u8; BLOCK_BYTES];
    assert_eq!(client.read(7, &mut got), Ok(()));
    assert_eq!(got, payload);

    client.release();
    assert_eq!(client.blocks(), Err(SlotError::NotAcquired));
    assert_eq!(
        *seen.borrow(),
        alloc::vec![
            (1, Request::Acquire),
            (2, Request::Write { block: 7 }),
            (3, Request::Read { block: 7 }),
            (4, Request::Release),
        ]
    );
}

#[test]
fn unanswered_request_times_out_and_cancels_cleanly() {
    let shared = LocalShared::new();
    let worker = Worker::new(shared.clone());
    let host = ScriptedHost::new(true, 250);
    let wakes = host.wakes.clone();

    let mut client = Client::new(shared.clone(), host).with_timeouts(1_000, 1_000);
    assert_eq!(client.acquire(), Err(SlotError::Timeout));
    assert_eq!(wakes.get(), 1);
    assert!(shared.with(|m| m.is_idle()));
    let mut wbuf = [0u8; BLOCK_BYTES];
    assert_eq!(worker.take(&mut wbuf), None);
}

#[test]
fn running_request_that_times_out_discards_late_reply_and_does_not_answer_next_call() {
    let shared = LocalShared::new();
    let worker = Worker::new(shared.clone());
    let worker_wait = Worker::new(shared.clone());
    let in_flight = Rc::new(Cell::new(Option::<u32>::None));
    let in_flight_wake = in_flight.clone();
    let in_flight_wait = in_flight.clone();
    let wait_ticks = Rc::new(Cell::new(0u32));
    let wait_ticks_cb = wait_ticks.clone();

    let host = ScriptedHost::new(true, 500)
        .with_on_wake(move || {
            let mut wbuf = [0u8; BLOCK_BYTES];
            if let Some(job) = worker.take(&mut wbuf) {
                if job.id == 1 {
                    in_flight_wake.set(Some(job.id));
                } else {
                    let rbuf = [0x5Au8; BLOCK_BYTES];
                    assert!(worker.finish(job.id, Reply::ReadOk, Some(&rbuf)));
                }
            }
        })
        .with_on_wait(move || {
            let ticks = wait_ticks_cb.get() + 1;
            wait_ticks_cb.set(ticks);
            if ticks == 3 {
                if let Some(stale_id) = in_flight_wait.take() {
                    let stale_buf = [0xEEu8; BLOCK_BYTES];
                    assert!(worker_wait.finish(stale_id, Reply::ReadOk, Some(&stale_buf)));
                }
            }
        });

    let mut client = Client::new(shared.clone(), host).with_timeouts(1_000, 1_000);
    let mut first = [0u8; BLOCK_BYTES];
    assert_eq!(client.read(0, &mut first), Err(SlotError::Timeout));
    assert_eq!(first, [0u8; BLOCK_BYTES]);

    let mut second = [0u8; BLOCK_BYTES];
    assert_eq!(client.read(1, &mut second), Ok(()));
    assert_eq!(second, [0x5Au8; BLOCK_BYTES]);
    assert!(shared.with(|m| m.is_idle()));
}

#[test]
fn driver_error_propagates_and_failed_write_never_reports_ok() {
    let shared = LocalShared::new();
    let worker = Worker::new(shared.clone());
    let host = ScriptedHost::new(true, 100).with_on_wake(move || {
        let mut wbuf = [0u8; BLOCK_BYTES];
        if let Some(job) = worker.take(&mut wbuf) {
            let err = match job.request {
                Request::Acquire => DriverError::UnsupportedCardVersion,
                Request::Read { .. } => DriverError::Crc,
                Request::Write { .. } => DriverError::Timeout,
                Request::Release => {
                    worker.finish(job.id, Reply::Ok, None);
                    return;
                }
            };
            worker.finish(job.id, Reply::Err(SlotError::Driver(err)), None);
        }
    });

    let mut client = Client::new(shared, host).with_timeouts(5_000, 5_000);
    assert_eq!(
        client.acquire(),
        Err(SlotError::Driver(DriverError::UnsupportedCardVersion))
    );
    let mut into = [0u8; BLOCK_BYTES];
    assert_eq!(
        client.read(0, &mut into),
        Err(SlotError::Driver(DriverError::Crc))
    );
    let from = [0x11u8; BLOCK_BYTES];
    assert_eq!(
        client.write(0, &from),
        Err(SlotError::Driver(DriverError::Timeout))
    );
}

#[test]
fn no_card_answers_before_any_request() {
    let shared = LocalShared::new();
    let worker = Worker::new(shared.clone());
    let mut wbuf = [0u8; BLOCK_BYTES];
    assert_eq!(worker.take(&mut wbuf), None);
    assert!(!worker.finish(1, Reply::Acquired { blocks: 10 }, None));

    let host = ScriptedHost::new(false, 100);
    let wakes = host.wakes.clone();
    let mut client = Client::new(shared, host);

    assert!(!client.present());
    assert_eq!(client.acquire(), Err(SlotError::Absent));
    let mut buf = [0u8; BLOCK_BYTES];
    assert_eq!(client.read(0, &mut buf), Err(SlotError::Absent));
    assert_eq!(client.write(0, &buf), Err(SlotError::Absent));
    assert_eq!(client.blocks(), Err(SlotError::Absent));
    assert_eq!(CardSaid::probe(&mut client), CardSaid::Absent);
    assert_eq!(wakes.get(), 0);
    assert_eq!(worker.take(&mut wbuf), None);
}

#[test]
fn two_calls_produce_two_distinct_requests() {
    let shared = LocalShared::new();
    let worker = Worker::new(shared.clone());
    let seen_ids = Rc::new(RefCell::new(Vec::<u32>::new()));
    let seen_ids_w = seen_ids.clone();

    let host = ScriptedHost::new(true, 100).with_on_wake(move || {
        let mut wbuf = [0u8; BLOCK_BYTES];
        if let Some(job) = worker.take(&mut wbuf) {
            seen_ids_w.borrow_mut().push(job.id);
            let byte = job.id as u8;
            let rbuf = [byte; BLOCK_BYTES];
            worker.finish(job.id, Reply::ReadOk, Some(&rbuf));
        }
    });

    let mut client = Client::new(shared, host);
    let mut a = [0u8; BLOCK_BYTES];
    let mut b = [0u8; BLOCK_BYTES];
    assert_eq!(client.read(3, &mut a), Ok(()));
    assert_eq!(client.read(3, &mut b), Ok(()));
    assert_eq!(*seen_ids.borrow(), alloc::vec![1, 2]);
    assert_eq!(a, [1u8; BLOCK_BYTES]);
    assert_eq!(b, [2u8; BLOCK_BYTES]);
}

#[test]
fn bad_block_length_and_out_of_range_fail_without_sending_request() {
    let shared = LocalShared::new();
    let host = ScriptedHost::new(true, 100);
    let wakes = host.wakes.clone();
    let mut client = Client::new(shared, host);

    let mut short = [0u8; 511];
    assert_eq!(client.read(0, &mut short), Err(SlotError::BadBlockLength));
    assert_eq!(client.write(0, &short), Err(SlotError::BadBlockLength));

    let mut full = [0u8; BLOCK_BYTES];
    let oob = u64::from(u32::MAX) + 1;
    assert_eq!(client.read(oob, &mut full), Err(SlotError::OutOfRange));
    assert_eq!(client.write(oob, &full), Err(SlotError::OutOfRange));
    assert_eq!(wakes.get(), 0);
}
