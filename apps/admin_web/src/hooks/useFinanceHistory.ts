import { useQuery } from "@tanstack/react-query";
import {
  fetchFinanceHistory,
  financeHistoryRecordIds,
  type FinanceHistorySheet,
} from "../lib/financeHistory";
import { keys } from "../lib/queryKeys";

export function useFinanceHistoryIndex(sheet: FinanceHistorySheet) {
  const query = useQuery({
    queryKey: keys.financeHistory(sheet),
    queryFn: () => fetchFinanceHistory(sheet),
  });
  return {
    ...query,
    recordIds: financeHistoryRecordIds(query.data ?? []),
  };
}

export function useFinanceRecordHistory(
  sheet: FinanceHistorySheet,
  recordId: string,
  enabled: boolean,
) {
  return useQuery({
    queryKey: keys.financeHistoryRecord(sheet, recordId),
    queryFn: () => fetchFinanceHistory(sheet, recordId),
    enabled,
  });
}
