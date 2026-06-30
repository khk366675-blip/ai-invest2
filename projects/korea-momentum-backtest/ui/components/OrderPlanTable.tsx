import type { CsvRow } from "@/lib/csv";
import { DataTable } from "@/components/DataTable";

export function OrderPlanTable({ rows }: { rows: CsvRow[] }) {
  return (
    <DataTable
      rows={rows}
      empty="아직 order_plan.csv가 없습니다. 먼저 월간 주문계획 생성 명령어를 실행하세요."
      columns={[
        { key: "tic", label: "Tic" },
        { key: "name", label: "Name" },
        { key: "action", label: "Action", format: "badge" },
        { key: "current_quantity", label: "Qty" },
        { key: "current_weight", label: "Current W", format: "percent" },
        { key: "target_weight", label: "Target W", format: "percent" },
        { key: "diff_value", label: "Diff", format: "money" },
        { key: "order_quantity", label: "Order Qty" },
        { key: "estimated_trade_value", label: "Trade Value", format: "money" },
        { key: "estimated_fee", label: "Fee", format: "money" },
        { key: "estimated_tax", label: "Tax", format: "money" },
        { key: "reason", label: "Reason" },
      ]}
    />
  );
}
