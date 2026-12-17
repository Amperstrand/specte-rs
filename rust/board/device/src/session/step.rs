//! The steps of the session into its model: an action is taken, the screens it leaves are forgotten down to what
//! it keeps, a command the model took is answered, and a screen the model comes to is shown, with the request of
//! the host ended when this finished it.

use alloc::string::String;
use alloc::vec::Vec;

use specte_model::{Action, Snapshot};

use super::line::ack;

use super::Session;
use super::WAY_KEPT;

impl Session {
    pub(super) fn act(&mut self, action: &Action) -> Result<Snapshot, String> {
        let result = self.model.act(action);
        self.forget();
        result
    }

    /// The model notes every screen it emits and forgets none, which a simulator on a host
    /// can afford; a device that stays on for days cannot.
    pub(super) fn forget(&mut self) {
        if self.model.trace.len() > WAY_KEPT {
            let forget = self.model.trace.len() - WAY_KEPT;
            self.model.trace.drain(..forget);
        }
    }

    /// A command the model took: the screen it shows, the answer of the request of the host
    /// if this finished it, then the acknowledgement.
    pub(super) fn answered(
        &mut self,
        kind: &str,
        result: Result<Snapshot, String>,
        out: &mut Vec<String>,
    ) {
        match result {
            Ok(snap) => {
                self.came_to(&snap, out);
                out.push(ack(kind, self.seq, true, None));
            }
            Err(e) => out.push(ack(kind, self.seq, false, Some(&e))),
        }
    }

    /// The model came to a screen: the screen is shown, and the answer of the request of
    /// the host is sent if this finished it. The acknowledgement is the caller's to say.
    pub(super) fn came_to(&mut self, snap: &Snapshot, out: &mut Vec<String>) {
        let under = if self.signing_alert_open() {
            Some(self.model.close_host_popup())
        } else {
            None
        };
        self.forget();
        self.shown(under.as_ref().unwrap_or(snap), out);
        self.finish_host(out);
    }
}
