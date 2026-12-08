import { describe, expect, it } from "vitest";
import { explainWhatsAppHistoryError } from "./whatsappHistoryError";

const RAW =
  'Meta Graph 400: {"error":{"message":"This API is only available to WhatsApp Business App phone numbers onboarded on to WhatsApp Business Platform","code":131000,"type":"OAuthException","error_subcode":10,"fbtrace_id":"trace-1"}}';

describe("explainWhatsAppHistoryError", () => {
  it("replaces Meta's onboarded-number refusal with the recovery steps", () => {
    const shown = explainWhatsAppHistoryError(RAW);
    expect(shown).toContain("Offboard it in WhatsApp Manager");
    expect(shown).toContain("within 24 hours");
    expect(shown).not.toContain("fbtrace");
    expect(shown).not.toContain("OAuthException");
  });

  it("leaves a different failure, and an already explained one, unchanged", () => {
    expect(explainWhatsAppHistoryError("Meta refused the history request")).toBe("Meta refused the history request");
    const explained = explainWhatsAppHistoryError(RAW);
    expect(explainWhatsAppHistoryError(explained)).toBe(explained);
    expect(explainWhatsAppHistoryError("")).toBe("");
  });
});
