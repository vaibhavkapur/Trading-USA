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

fn action(order: &OrderAggregate, kind: u8, amount: i64) -> Change {
    match kind {
        0 => Change::CancelRequested {
            outcome: Outcome::Accept,
        },
        1 => Change::ReplaceRequested {
            shares: amount,
            outcome: Outcome::Accept,
        },
        2..=4 => Change::GatewayReported {
            request_version: order.pending.map_or(0, |pending| pending.request_version),
            outcome: [Outcome::Accept, Outcome::Unknown, Outcome::Reject][usize::from(kind - 2)],
        },
        _ => Change::Filled {
            fill: Fill {
                exec_id: format!("E{}", order.version + 1),
                shares: amount,
                price_cents: 1500,
                fee_cents: 1,
            },
        },
    }
}

proptest! {
    #[test]
    fn arbitrary_fills_and_requests_conserve_shares(
        total in 1..=1000i64,
        steps in prop::collection::vec((0..6u8, 1..1000i64), 1..80)
    ) {
        let mut order = working(total);
        for (kind, amount) in steps {
            let change = action(&order, kind, amount);
            let version = order.version + 1;
            let result = apply(Some(order.clone()), version, &change);
            let active = matches!(order.status, Status::Working | Status::PartiallyFilled);
            if matches!(change, Change::Filled { .. }) {
                prop_assert_eq!(result.is_ok(), active && amount <= order.open_shares());
            }
            if !active {
                prop_assert!(result.is_err());
            }
            if let Ok(next) = result {
                prop_assert_eq!(next.version, version);
                prop_assert!(next.filled >= order.filled);
                prop_assert!(next.open_shares() >= 0);
                prop_assert_eq!(next.filled + next.canceled + next.open_shares(), next.shares);
                if matches!(next.status, Status::Filled | Status::Canceled | Status::Rejected) {
                    prop_assert_eq!(next.open_shares(), 0);
                    prop_assert!(next.pending.is_none());
                }
                order = next;
            }
        }
    }
}
