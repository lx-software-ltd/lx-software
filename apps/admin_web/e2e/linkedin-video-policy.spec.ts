import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { mockAdminContentSecurityPolicy } from "../../../backend/infrastructure/lib/admin-content-security-policy";

const FIXTURE = readFileSync(new URL("./fixtures/four-seconds.mp4", import.meta.url));

test("prepare reads a blob video when the file header has no duration", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one Chromium player pass");
  test.setTimeout(60_000);
  const response = await page.goto("/");
  expect(response?.headers()["content-security-policy"] ?? "").toBe(mockAdminContentSecurityPolicy());
  const result = await page.evaluate(async (encoded) => {
    const binary = atob(encoded);
    const bytes = new Uint8Array(80_000);
    for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
    const freeSize = bytes.length - binary.length;
    const view = new DataView(bytes.buffer);
    view.setUint32(binary.length, freeSize);
    bytes[binary.length + 4] = 0x66;
    bytes[binary.length + 5] = 0x72;
    bytes[binary.length + 6] = 0x65;
    bytes[binary.length + 7] = 0x65;
    let blanked = false;
    for (let index = 4; index < binary.length - 24; index += 1) {
      if (
        bytes[index] === 0x6d
        && bytes[index + 1] === 0x76
        && bytes[index + 2] === 0x68
        && bytes[index + 3] === 0x64
        && bytes[index + 4] === 0
      ) {
        bytes[index + 20] = 0xff;
        bytes[index + 21] = 0xff;
        bytes[index + 22] = 0xff;
        bytes[index + 23] = 0xff;
        blanked = true;
        break;
      }
    }
    if (!blanked) return { ok: false, message: "no mvhd" };
    const mod = await import("/src/lib/fitLinkedInVideo.ts");
    const file = new File([bytes], "clip.mp4", { type: "video/mp4" });
    try {
      const prepared = await mod.prepareLinkedInVideo(file);
      return { ok: true, type: prepared.contentType, bytes: atob(prepared.dataBase64).length };
    } catch (error) {
      return { ok: false, message: error instanceof Error ? error.message : "failed" };
    }
  }, FIXTURE.toString("base64"));
  expect(result.ok, JSON.stringify(result)).toBe(true);
  if (result.ok) expect(result.type).toBe("video/mp4");
});
