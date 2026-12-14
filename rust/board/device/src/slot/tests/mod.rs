use super::*;
use alloc::boxed::Box;
use core::cell::{Cell, RefCell};
use std::rc::Rc;

mod concurrency;
mod fat;
mod handshake;
mod reporting;

#[derive(Clone)]
struct LocalShared(Rc<RefCell<Mailbox>>);

impl LocalShared {
    fn new() -> Self {
        Self(Rc::new(RefCell::new(Mailbox::new())))
    }
}

impl Shared for LocalShared {
    fn with<R>(&self, f: impl FnOnce(&mut Mailbox) -> R) -> R {
        f(&mut self.0.borrow_mut())
    }
}

struct ScriptedHost {
    present: Rc<Cell<bool>>,
    now_us: Rc<Cell<u64>>,
    step_us: u64,
    wakes: Rc<Cell<u32>>,
    on_wake: RefCell<Box<dyn FnMut()>>,
    on_wait: RefCell<Box<dyn FnMut()>>,
}

impl ScriptedHost {
    fn new(present: bool, step_us: u64) -> Self {
        Self {
            present: Rc::new(Cell::new(present)),
            now_us: Rc::new(Cell::new(0)),
            step_us,
            wakes: Rc::new(Cell::new(0)),
            on_wake: RefCell::new(Box::new(|| {})),
            on_wait: RefCell::new(Box::new(|| {})),
        }
    }

    fn with_on_wake(self, f: impl FnMut() + 'static) -> Self {
        *self.on_wake.borrow_mut() = Box::new(f);
        self
    }

    fn with_on_wait(self, f: impl FnMut() + 'static) -> Self {
        *self.on_wait.borrow_mut() = Box::new(f);
        self
    }
}

impl Host for ScriptedHost {
    fn present(&self) -> bool {
        self.present.get()
    }

    fn now_us(&self) -> u64 {
        self.now_us.get()
    }

    fn wake_worker(&self) {
        self.wakes.set(self.wakes.get() + 1);
        (self.on_wake.borrow_mut())();
    }

    fn wait(&self) {
        self.now_us.set(self.now_us.get() + self.step_us);
        (self.on_wait.borrow_mut())();
    }
}
