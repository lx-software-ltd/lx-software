import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

const FIXTURE = readFileSync(new URL("./fixtures/four-seconds.mp4", import.meta.url));

/** The fixture is a 160×120 clip. Pad it so the draft stores those frames unchanged. */
function storedClip(): Buffer {
  const bytes = Buffer.alloc(80_000);
  FIXTURE.copy(bytes);
  const freeSize = bytes.length - FIXTURE.length;
  bytes.writeUInt32BE(freeSize, FIXTURE.length);
  bytes.write("free", FIXTURE.length + 4, "ascii");
  return bytes;
}

test("a draft video keeps the shape of its own frame", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one desktop player pass");
  test.setTimeout(60_000);
  await page.goto("/lx-software?tab=linkedin&section=drafts&linkedin-post=li_hook");
  await page.getByRole("button", { name: "Remove picture 1" }).click();
  await expect(page.getByRole("img", { name: "I wrote the way back first." })).toHaveCount(0);

  await page.getByLabel("Pictures or videos").setInputFiles({
    name: "clip.mp4",
    mimeType: "video/mp4",
    buffer: storedClip(),
  });

  const videos = page.locator("video.linkedin-draft-video");
  await expect(videos).toHaveCount(2, { timeout: 20_000 });
  const video = videos.first();
  await expect.poll(async () => video.evaluate((el: HTMLVideoElement) => el.videoWidth)).toBe(160);

  const box = await video.evaluate((el: HTMLVideoElement) => {
    const rect = el.getBoundingClientRect();
    return {
      videoWidth: el.videoWidth,
      videoHeight: el.videoHeight,
      width: rect.width,
      height: rect.height,
      objectFit: getComputedStyle(el).objectFit,
    };
  });
  expect(box.videoHeight).toBe(120);
  expect(box.objectFit).toBe("contain");
  const frame = box.videoWidth / box.videoHeight;
  expect(Math.abs(box.width / box.height - frame)).toBeLessThan(0.08);
  await page.locator("[aria-label='Post preview']").screenshot({
    path: "/opt/cursor/artifacts/draft-video-preview.png",
  });
  await video.screenshot({ path: "/opt/cursor/artifacts/draft-video-frame.png" });
});
