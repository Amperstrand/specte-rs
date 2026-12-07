fn main() {
    // Recipe from the pinned Slint's own docs (slint-1.15.1/mcu.md): embed images/fonts in the
    // form the software renderer consumes.
    slint_build::compile_with_config(
        "ui/probe.slint",
        slint_build::CompilerConfiguration::new()
            .embed_resources(slint_build::EmbedResourcesKind::EmbedForSoftwareRenderer),
    )
    .expect("Slint UI must compile");
}
