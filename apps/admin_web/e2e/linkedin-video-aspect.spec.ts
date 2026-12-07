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
  const preview = page.locator("[aria-label='Post preview']");
  const picture = preview.getByRole("img");
  await expect(picture).toBeVisible();
  await expect.poll(async () => picture.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
  const pictureBox = await picture.evaluate((el: HTMLImageElement) => {
    const rect = el.getBoundingClientRect();
    return {
      naturalWidth: el.naturalWidth,
      naturalHeight: el.naturalHeight,
      width: rect.width,
      height: rect.height,
      top: rect.top,
      objectFit: getComputedStyle(el).objectFit,
    };
  });
  expect(pictureBox.naturalHeight).toBeGreaterThan(0);
  expect(pictureBox.objectFit).toBe("contain");
  const pictureFrame = pictureBox.naturalWidth / pictureBox.naturalHeight;
  expect(Math.abs(pictureBox.width / pictureBox.height - pictureFrame)).toBeLessThan(0.08);
  const textBox = await preview.getByText("A rollback is a design decision.").boundingBox();
  expect(textBox).not.toBeNull();
  expect(pictureBox.top).toBeGreaterThan((textBox?.y ?? 0) + (textBox?.height ?? 0) - 1);
  const capped = await page.evaluate(async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 1080;
    canvas.height = 1920;
    const host = document.createElement("div");
    host.style.width = "640px";
    const image = document.createElement("img");
    image.className = "d-block linkedin-draft-media";
    host.append(image);
    document.body.append(host);
    const loaded = new Promise<void>((resolve) => {
      image.onload = () => resolve();
    });
    image.src = canvas.toDataURL("image/png");
    await loaded;
    const rect = image.getBoundingClientRect();
    host.remove();
    return { height: rect.height, width: rect.width, limit: window.innerHeight * 0.7 };
  });
  expect(capped.height).toBeLessThanOrEqual(capped.limit + 2);
  expect(capped.height).toBeGreaterThan(200);
  expect(Math.abs(capped.width / capped.height - 1080 / 1920)).toBeLessThan(0.05);
  await preview.screenshot({ path: testInfo.outputPath("draft-picture-preview.png") });

  await page.getByRole("button", { name: "Remove picture 1" }).click();
  await expect(page.getByRole("img", { name: "I wrote the way back first." })).toHaveCount(0);

  await page.getByLabel("Pictures or videos").setInputFiles({
    name: "clip.mp4",
    mimeType: "video/mp4",
    buffer: storedClip(),
  });

  const videos = page.locator("video.linkedin-draft-media");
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
  const previewVideo = await preview.locator("video.linkedin-draft-media").boundingBox();
  const textAgain = await preview.getByText("A rollback is a design decision.").boundingBox();
  expect(previewVideo).not.toBeNull();
  expect(textAgain).not.toBeNull();
  expect(previewVideo!.y).toBeGreaterThan(textAgain!.y + textAgain!.height - 1);
  await preview.screenshot({ path: testInfo.outputPath("draft-video-preview.png") });
  await video.screenshot({ path: testInfo.outputPath("draft-video-frame.png") });
});
