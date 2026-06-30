# Monthly Order Plan

This file is a paper trading review plan only. It is not an order instruction.
No broker API, order routing, or automated execution is connected.

## Summary

- Generated at: 2026-05-05 11:32:51
- Signal date: 2026-05-04
- Price date: 2026-05-04
- Next monthly rebalance reference date: 2026-06-01
- Current total assets: 10,000,000 KRW
- Current cash: 10,000,000 KRW
- Projected cash after estimated trades: 1,473,061 KRW
- Target stock weight: 100.00%
- Target cash weight: 0.00%

## Order Summary

- BUY estimated trade value: 8,521,400 KRW
- SELL estimated trade value: 0 KRW
- HOLD rows: 0

## BUY

| tic | name | action | current_quantity | current_weight | target_weight | order_quantity | reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 000660 | SK하이닉스 | BUY | 0 | 0.00% | 20.00% | 1 | buy_to_target |
| 005930 | 삼성전자 | BUY | 0 | 0.00% | 20.00% | 8 | buy_to_target |
| 006400 | 삼성SDI | BUY | 0 | 0.00% | 20.00% | 2 | buy_to_target |
| 006800 | 미래에셋증권 | BUY | 0 | 0.00% | 20.00% | 28 | buy_to_target |
| 009150 | 삼성전기 | BUY | 0 | 0.00% | 20.00% | 2 | buy_to_target |

## SELL

- None

## HOLD

- None

## Risk Checks

- PASS: target weights respect max_position and total stock exposure limits
- PASS: buy orders are scaled to available cash including estimated fees and slippage
- PASS: sell quantities do not exceed current holdings
- PASS: this module creates a review plan only; no broker API or order execution is called

## Warning

- Review manually before any action.
- This project does not place orders.
- Monthly rebalance remains the only operating rebalance cycle; daily monitoring is alert-only.
