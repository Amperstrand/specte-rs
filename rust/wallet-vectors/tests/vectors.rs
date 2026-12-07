//! Every vector under `vectors/`: one test function per vector, named after the vector id.

mod common;

include!(concat!(env!("OUT_DIR"), "/cases.rs"));
