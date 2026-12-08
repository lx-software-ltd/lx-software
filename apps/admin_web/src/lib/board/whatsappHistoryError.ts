/**
 * The same sentence `board_meta_whatsapp._NOT_ONBOARDED` stores after Meta
 * refuses a history import. Shown for a refusal that was saved before this
 * wording, so the owner does not have to click Retry to read it.
 */
export const WHATSAPP_HISTORY_NOT_ONBOARDED =
  "History import only works for a WhatsApp Business app number onboarded through Connect WhatsApp, and only within 24 hours. Meta refused this number. Offboard it in WhatsApp Manager, connect it again here, accept history sharing on the phone, then import. Do not use Add phone number.";

const NOT_ONBOARDED = "only available to WhatsApp Business App";

export function explainWhatsAppHistoryError(raw: string): string {
  if (!raw) return "";
  if (raw.includes(NOT_ONBOARDED)) return WHATSAPP_HISTORY_NOT_ONBOARDED;
  return raw;
}
