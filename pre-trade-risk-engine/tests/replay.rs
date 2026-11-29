use pre_trade_risk_engine::replay;
use std::path::Path;
#[test]
fn full_session_matches_reviewed_output_and_ledger() {
    let run = replay::run(Path::new("fixtures/session.json"), None).unwrap();
    assert_eq!(
        run.lines.join("\n") + "\n",
        include_str!("../fixtures/expected.txt")
    );
    let l = run.store.ledger().unwrap();
    assert!(l.inconsistent);
    assert_eq!(l.reservations.len(), 3);
    assert_eq!(l.snapshot.accounts["PAPER"].positions["ALFA"], 0);
    assert_eq!(run.store.audit().unwrap().len(), run.lines.len() + 1);
}

#[test]
fn replay_refuses_an_existing_output() {
    let dir = tempfile::tempdir().unwrap();
    let output = dir.path().join("existing");
    std::fs::write(&output, b"original").unwrap();
    assert!(replay::run(Path::new("fixtures/session.json"), Some(&output)).is_err());
    assert_eq!(std::fs::read(output).unwrap(), b"original");
}
