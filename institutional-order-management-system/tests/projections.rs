use institutional_oms::{domain::*, projection::Statement, store::Store};
use rusqlite::Connection;

#[test]
fn live_full_replay_and_rebuilt_snapshot_suffix_match_broker_statement() {
    let requests: Vec<Request> =
        serde_json::from_str(include_str!("../fixtures/commands.json")).unwrap();
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("book.sqlite");
    let mut db = Store::open(&path).unwrap();
    for r in &requests {
        db.command(r).unwrap();
        db.drain().unwrap();
        if matches!(r.command, OrderCommand::Fill { .. }) {
            assert_eq!(db.snapshot().unwrap(), 3);
        }
    }
    let live = db.state().unwrap();
    assert_eq!(live, db.replay().unwrap());
    for from_snapshot in [true, false] {
        Connection::open(&path)
            .unwrap()
            .execute_batch("DELETE FROM orders; DELETE FROM positions;")
            .unwrap();
        assert_eq!(db.rebuild(from_snapshot).unwrap(), 5);
        assert_eq!(db.state().unwrap(), live);
    }
    let mut statement: Statement =
        serde_json::from_str(include_str!("../fixtures/statement.json")).unwrap();
    assert!(live.reconcile(&statement).unwrap().is_empty());
    statement.cash_cents += 1;
    statement.orders.clear();
    statement.shares_by_symbol.insert("AAA".into(), 0);
    assert_eq!(live.reconcile(&statement).unwrap().len(), 3);
    statement.as_of_event -= 1;
    assert!(matches!(
        live.reconcile(&statement),
        Err(Error::Conflict(_))
    ));
}

#[test]
fn out_of_order_delivery_rolls_back_and_preserves_checkpoint() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("book.sqlite");
    let mut db = Store::open(&path).unwrap();
    let requests: Vec<Request> =
        serde_json::from_str(include_str!("../fixtures/commands.json")).unwrap();
    let mut r = requests[0].clone();
    db.command(&r).unwrap();
    r.order_id = "OTHER".into();
    r.client_key = "OTHER".into();
    db.command(&r).unwrap();
    let sql = Connection::open(&path).unwrap();
    sql.execute("INSERT INTO stream(event_id) VALUES(2)", [])
        .unwrap();
    assert!(matches!(db.drain(), Err(Error::Corrupt(_))));
    assert_eq!(db.state().unwrap().as_of_event, 0);
    assert_eq!(
        sql.query_row("SELECT ack FROM consumer", [], |r| r.get::<_, i64>(0))
            .unwrap(),
        0
    );
}
#[test]
fn sell_fill_credits_cash_net_of_fees() {
    let mut db = Store::open(":memory:").unwrap();
    let mut requests: Vec<Request> =
        serde_json::from_str(include_str!("../fixtures/commands.json")).unwrap();
    if let OrderCommand::Submit { side, .. } = &mut requests[0].command {
        *side = Side::Sell;
    }
    for r in &requests {
        db.command(r).unwrap();
        db.drain().unwrap();
    }
    let position = &db.state().unwrap().positions["XYZ"];
    assert_eq!(
        (position.shares, position.cash_cents, position.fees_cents),
        (-40, 500960, 40)
    );
}
