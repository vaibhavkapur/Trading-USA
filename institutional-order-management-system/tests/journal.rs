use institutional_oms::{domain::*, store::*};
use rusqlite::Connection;

pub fn submit() -> Request {
    Request {
        schema_version: 1,
        client_key: "K1".into(),
        order_id: "O1".into(),
        expected_version: 0,
        command: OrderCommand::Submit {
            symbol: "XYZ".into(),
            side: Side::Buy,
            shares: 100,
            outcome: Outcome::Accept,
        },
    }
}

#[test]
fn receipt_outbox_and_append_are_atomic() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("oms.sqlite");
    let mut store = Store::open(&path).unwrap();
    let db = Connection::open(&path).unwrap();
    db.execute_batch(
        "CREATE TRIGGER fail BEFORE INSERT ON receipts BEGIN SELECT RAISE(ABORT,'fault'); END;",
    )
    .unwrap();
    assert!(store.command(&submit()).is_err());
    for table in ["journal", "outbox", "receipts"] {
        assert_eq!(
            db.query_row(&format!("SELECT count(*) FROM {table}"), [], |r| r
                .get::<_, i64>(0))
                .unwrap(),
            0
        );
    }
    db.execute_batch("DROP TRIGGER fail").unwrap();
    let e = store.command(&submit()).unwrap();
    assert_eq!(e, store.command(&submit()).unwrap());
    let mut bad = submit();
    bad.order_id = "other".into();
    assert!(matches!(store.command(&bad), Err(Error::Conflict(_))));
}

#[test]
fn redelivery_after_publish_and_after_apply_is_safe() {
    let mut db = Store::open(":memory:").unwrap();
    db.command(&submit()).unwrap();
    for fail in [Boundary::Published, Boundary::Applied] {
        assert!(
            db.tick(|p| if p == fail {
                Err(Error::Invalid("fault".into()))
            } else {
                Ok(())
            })
            .is_err()
        );
    }
    db.drain().unwrap();
    assert_eq!(db.order("O1").unwrap().unwrap().shares, 100);
}
