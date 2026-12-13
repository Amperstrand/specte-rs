//! The guards of the rows: how two values compare, and that a guard which is no expression holds.

use super::*;

/// Two values of one kind compare as the operators of that kind say, and another operator
/// says no; null against null is equal and nothing else; two values of two kinds are
/// never equal.
#[test]
fn a_comparison_of_two_values_of_a_kind_compares_and_no_other_operator_holds() {
    use Val::*;
    for (a, b, op, holds) in [
        (Int(3), Int(3), "==", true),
        (Int(3), Int(4), "==", false),
        (Int(3), Int(4), "!=", true),
        (Int(3), Int(3), "!=", false),
        (Int(3), Int(3), ">=", true),
        (Int(3), Int(4), ">=", false),
        (Int(4), Int(3), ">", true),
        (Int(3), Int(4), "<", true),
        (Int(3), Int(3), "<=", true),
        (Int(4), Int(3), "<=", false),
        (Int(3), Int(4), "<>", false),
        (Int(3), Int(3), "like", false),
        (Str("a".into()), Str("a".into()), "==", true),
        (Str("a".into()), Str("b".into()), "!=", true),
        (Str("a".into()), Str("b".into()), "<", false),
        (Bool(true), Bool(true), "==", true),
        (Bool(true), Bool(false), "!=", true),
        (Bool(true), Bool(true), "!=", false),
        (Bool(false), Bool(false), "==", true),
        (Bool(true), Bool(false), ">", false),
        (Null, Null, "==", true),
        (Null, Null, "!=", false),
        (Null, Int(1), "==", false),
        (Null, Int(1), "!=", true),
        (Null, Str("".into()), "==", false),
        (Int(1), Null, "!=", true),
        (Int(1), Str("1".into()), "==", false),
        (Int(1), Str("1".into()), "!=", true),
        (Int(1), Str("1".into()), "<", false),
    ] {
        assert_eq!(a.cmp(&b, op), holds, "{a:?} {op} {b:?}");
    }
}

/// A guard that is neither a list nor `false` holds: what says nothing keeps no row.
#[test]
fn a_guard_that_is_no_expression_holds() {
    for said in [
        J::Null,
        J::from("page lines"),
        J::from(3),
        J::Array(Vec::new()),
    ] {
        assert!(eval(&said, &BTreeMap::new(), &BTreeMap::new()), "{said}");
    }
    assert!(!eval(&J::from(false), &BTreeMap::new(), &BTreeMap::new()));
}
