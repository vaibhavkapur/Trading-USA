use institutional_oms::domain::*;
use proptest::prelude::*;

fn working(shares: i64) -> OrderAggregate {
    let submitted = apply(
        None,
        1,
        &Change::SubmitRequested {
            symbol: "XYZ".into(),
            side: Side::Buy,
            shares,
            outcome: Outcome::Accept,
        },
    )
    .unwrap();
    apply(
        Some(submitted),
        2,
        &Change::GatewayReported {
            request_version: 1,
            outcome: Outcome::Accept,
        },
    )
    .unwrap()
}

proptest! {
    #[test]
    fn arbitrary_fills_and_requests_conserve_shares(total in 1..=1000i64, steps in prop::collection::vec((0..6u8,1..1000i64),1..80)) {
        let mut o = working(total);
        for (action,amount) in steps {
            let v = o.version+1;
            let change = match action {
                0 => Change::CancelRequested{outcome:Outcome::Accept},
                1 => Change::ReplaceRequested{shares:amount,outcome:Outcome::Accept},
                2..=4 => Change::GatewayReported{request_version:o.pending.map_or(0,|p|p.request_version),outcome:[Outcome::Accept,Outcome::Unknown,Outcome::Reject][(action-2) as usize]},
                _ => Change::Filled{fill:Fill{exec_id:format!("E{v}"),shares:amount,price_cents:1500,fee_cents:1}},
            };
            if let Ok(next) = apply(Some(o.clone()),v,&change) {
                prop_assert!(next.filled >= o.filled);
                prop_assert!(next.open_shares() >= 0);
                prop_assert_eq!(next.filled+next.canceled+next.open_shares(),next.shares);
                if matches!(next.status,Status::Filled|Status::Canceled|Status::Rejected) { prop_assert_eq!(next.open_shares(),0); }
                o=next;
            }
        }
    }
}
