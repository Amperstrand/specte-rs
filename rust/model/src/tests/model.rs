//! The model itself: it can be shared between threads, and a wipe clears the secrets it holds for a time.

use super::*;

#[test]
fn the_model_can_be_shared_between_threads() {
    // the simulator keeps one model behind a mutex shared by its threads, so the injected
    // clock has to be `Send` too (`Clock: Send`)
    fn requires_send<T: Send>(_: &T) {}
    let model = Model::new(Spec::load(), "boot", BTreeMap::new());
    requires_send(&model);
    let model = Model::with_clock(
        Spec::load(),
        "boot",
        BTreeMap::new(),
        Box::new(FixedClock(1)),
    );
    requires_send(&model);
}

/// A wipe leaves none of the secrets the model holds for a time: each variable is what
/// it was at the first start.
#[test]
fn wipe_clears_transient_secret_vars() {
    let mut model = Model::new(Spec::load(), "prompt.wipe", BTreeMap::new());
    for var in Model::SECRET_VARS {
        model.set(var, Var::Str(format!("secret-{var}")));
    }
    model.act(&Action::Click("Confirm".into())).expect("wipe");
    for var in Model::SECRET_VARS {
        assert_eq!(model.str_var(var), "", "{var} was not cleared on wipe");
    }
    assert_eq!(model.vars.get("pin"), Some(&Var::Null));
    assert_eq!(model.vars.get("pin_tmp"), Some(&Var::Null));
    assert_eq!(model.vars.get("passphrase"), Some(&Var::Str(String::new())));
    assert_eq!(
        model.vars.get("recover_text"),
        Some(&Var::Str(String::new()))
    );
}
