use std::process::Command;

#[test]
fn process_crashes_and_fresh_consumers_match_golden_fixture() {
    let output = Command::new("python3")
        .args([
            "scripts/demo.py",
            "--binary",
            env!("CARGO_BIN_EXE_institutional-oms"),
        ])
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let summary: serde_json::Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(
        summary,
        serde_json::from_str::<serde_json::Value>(include_str!("../fixtures/expected.json"))
            .unwrap()
    );
}
