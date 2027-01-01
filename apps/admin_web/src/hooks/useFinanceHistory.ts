import { useQuery } from "@tanstack/react-query";
import {
  fetchFinanceHistory,
  fetchFinanceRecordHistory,
  type FinanceHistorySheet,
} from "../lib/financeHistory";
import { keys } from "../lib/queryKeys";

export function useFinanceSheetHistory(sheet: FinanceHistorySheet, enabled: boolean) {
  return useQuery({
    queryKey: keys.financeHistory(sheet),
    queryFn: () => fetchFinanceHistory(sheet),
    enabled,
  });
}

export function useFinanceRecordHistory(
  sheet: FinanceHistorySheet,
  recordId: string,
  enabled: boolean,
) {
  return useQuery({
    queryKey: keys.financeHistoryRecord(sheet, recordId),
    queryFn: () => fetchFinanceRecordHistory(sheet, recordId),
    enabled,
  });
}
