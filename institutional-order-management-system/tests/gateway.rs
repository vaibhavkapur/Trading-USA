use institutional_oms::{domain::*, store::Store};
use std::sync::{Arc, Barrier};

fn request(version: i64, key: &str, cmd: OrderCommand) -> Request {
    Request {
        schema_version: 1,
        order_id: "O1".into(),
        client_key: key.into(),
        expected_version: version,
        command: cmd,
    }
}
fn new_order(db: &mut Store, outcome: Outcome) {
    db.command(&request(
        0,
        "submit",
        OrderCommand::Submit {
            symbol: "XYZ".into(),
            side: Side::Buy,
            shares: 100,
            outcome,
        },
    ))
    .unwrap();
    db.drain().unwrap();
}
fn fill(v: i64, shares: i64) -> Request {
    request(
        v,
        "fill",
        OrderCommand::Fill {
            fill: Fill {
                exec_id: "exec".into(),
                shares,
                price_cents: 125,
                fee_cents: 5,
            },
        },
    )
}
#[test]
fn unknown_replace_requires_correlated_resolution_and_retains_old_terms() {
    let mut db = Store::open(":memory:").unwrap();
    new_order(&mut db, Outcome::Accept);
    db.command(&request(
        2,
        "amend",
        OrderCommand::Replace {
            shares: 80,
            outcome: Outcome::Unknown,
        },
    ))
    .unwrap();
    db.drain().unwrap();
    let unknown = db.order("O1").unwrap().unwrap();
    assert!(unknown.pending.unwrap().unknown);
    assert_eq!(unknown.shares, 100);
    db.command(&fill(4, 20)).unwrap();
    for (version, key) in [(2, "wrong"), (3, "correct")] {
        let result = db.command(&request(
            5,
            key,
            OrderCommand::Resolve {
                request_version: version,
                outcome: Outcome::Accept,
            },
        ));
        assert_eq!(result.is_ok(), version == 3);
    }
    db.drain().unwrap();
    assert_eq!(db.order("O1").unwrap().unwrap().open_shares(), 60);
}
#[test]
fn full_execution_closes_an_inflight_cancel_and_exec_retries_are_idempotent() {
    let mut db = Store::open(":memory:").unwrap();
    new_order(&mut db, Outcome::Accept);
    db.command(&request(
        2,
        "cancel",
        OrderCommand::Cancel {
            outcome: Outcome::Accept,
        },
    ))
    .unwrap();
    let r = fill(3, 100);
    let event = db.command(&r).unwrap();
    db.drain().unwrap();
    let mut retry = r.clone();
    retry.client_key = "another".into();
    assert_eq!(event, db.command(&retry).unwrap());
    let mut changed = fill(3, 99);
    changed.client_key = "bad".into();
    assert!(matches!(db.command(&changed), Err(Error::Conflict(_))));
    let order = db.order("O1").unwrap().unwrap();
    assert_eq!((order.status, order.version), (Status::Filled, 4));
}
#[test]
fn simultaneous_cancel_and_fill_only_one_wins_same_version() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("oms.sqlite");
    let mut db = Store::open(&path).unwrap();
    new_order(&mut db, Outcome::Accept);
    let barrier = Arc::new(Barrier::new(2));
    let handles = [
        fill(2, 30),
        request(
            2,
            "cancel",
            OrderCommand::Cancel {
                outcome: Outcome::Accept,
            },
        ),
    ]
    .map(|r| {
        let mut writer = Store::open(&path).unwrap();
        let ready = barrier.clone();
        std::thread::spawn(move || {
            ready.wait();
            writer.command(&r)
        })
    });
    let results = handles.map(|h| h.join().unwrap());
    assert_eq!(results.iter().filter(|r| r.is_ok()).count(), 1);
    assert_eq!(
        results
            .iter()
            .filter(|r| matches!(r, Err(Error::Conflict(_))))
            .count(),
        1
    );
    db.drain().unwrap();
}

#[test]
fn rejected_submit_and_confirmed_cancel_are_terminal() {
    for outcome in [Outcome::Reject, Outcome::Accept] {
        let mut db = Store::open(":memory:").unwrap();
        new_order(&mut db, outcome);
        if outcome == Outcome::Accept {
            db.command(&request(2, "cancel", OrderCommand::Cancel { outcome }))
                .unwrap();
            db.drain().unwrap();
        }
        let closed = db.order("O1").unwrap().unwrap();
        assert_eq!(closed.open_shares(), 0);
        assert_eq!(
            closed.status,
            if outcome == Outcome::Reject {
                Status::Rejected
            } else {
                Status::Canceled
            }
        );
        assert!(matches!(
            db.command(&fill(closed.version, 1)),
            Err(Error::Conflict(_))
        ));
        assert!(matches!(
            db.command(&request(
                closed.version,
                "again",
                OrderCommand::Replace {
                    shares: 20,
                    outcome
                }
            )),
            Err(Error::Conflict(_))
        ));
    }
}

#[test]
fn reduction_overtaken_by_partial_fill_is_rejected_on_routing() {
    let mut db = Store::open(":memory:").unwrap();
    new_order(&mut db, Outcome::Accept);
    db.command(&request(
        2,
        "reduce",
        OrderCommand::Replace {
            shares: 20,
            outcome: Outcome::Accept,
        },
    ))
    .unwrap();
    db.command(&fill(3, 40)).unwrap();
    db.drain().unwrap();
    let order = db.order("O1").unwrap().unwrap();
    assert_eq!((order.shares, order.filled, order.version), (100, 40, 5));
    assert!(order.pending.is_none());
}
