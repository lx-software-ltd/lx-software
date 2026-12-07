import { deflateSync } from "node:zlib";
import { expect, test } from "@playwright/test";

/** A 120×160 picture, so the second slide has a frame of its own. */
function portraitPng(): Buffer {
  const width = 120;
  const height = 160;
  const rows: Buffer[] = [];
  for (let y = 0; y < height; y += 1) {
    const row = Buffer.alloc(1 + width * 3);
    for (let x = 0; x < width; x += 1) {
      const offset = 1 + x * 3;
      row[offset] = 36;
      row[offset + 1] = 99;
      row[offset + 2] = y < 24 ? 160 : 72;
    }
    rows.push(row);
  }
  const signature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const chunk = (tag: string, data: Buffer) => {
    const name = Buffer.from(tag);
    const size = Buffer.alloc(4);
    size.writeUInt32BE(data.length);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(crc32(Buffer.concat([name, data])));
    return Buffer.concat([size, name, data, crc]);
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width);
  header.writeUInt32BE(height, 4);
  header[8] = 8;
  header[9] = 2;
  return Buffer.concat([
    signature,
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(Buffer.concat(rows))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

function crc32(bytes: Buffer): number {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit += 1) {
      crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

test("several draft pictures play one at a time under the text", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one desktop carousel pass");
  test.setTimeout(60_000);
  await page.goto("/lx-software?tab=linkedin&section=drafts&linkedin-post=li_hook");
  const preview = page.locator("[aria-label='Post preview']");
  await expect(preview.getByRole("img")).toBeVisible();

  await page.getByLabel("Pictures or videos").setInputFiles({
    name: "second.png",
    mimeType: "image/png",
    buffer: portraitPng(),
  });

  await expect(preview.getByRole("button", { name: "Picture 1" })).toBeVisible({ timeout: 20_000 });
  await expect(preview.getByRole("button", { name: "Picture 2" })).toBeVisible();
  const text = await preview.getByText("A rollback is a design decision.").boundingBox();
  const collage = await preview.getByRole("group", { name: "Post pictures" }).boundingBox();
  expect(text).not.toBeNull();
  expect(collage).not.toBeNull();
  expect(collage!.y).toBeGreaterThan(text!.y + text!.height - 1);
  await preview.screenshot({ path: testInfo.outputPath("draft-collage.png") });

  await preview.getByRole("button", { name: "Picture 2" }).click();
  const next = preview.getByRole("button", { name: "Next picture" });
  const previous = preview.getByRole("button", { name: "Previous picture" });
  await expect(next).toBeDisabled();
  await expect(previous).toBeEnabled();
  const nextBox = await next.boundingBox();
  expect(nextBox!.width).toBeGreaterThanOrEqual(44);
  expect(nextBox!.height).toBeGreaterThanOrEqual(44);
  await previous.click();
  await expect(preview.getByText("1/2")).toBeVisible();
  await expect(next).toBeEnabled();
  await preview.screenshot({ path: testInfo.outputPath("draft-picture-open.png") });
  await preview.getByRole("button", { name: "Close picture" }).click();
  await expect(preview.getByRole("button", { name: "Picture 1" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove picture 1" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove picture 2" })).toBeVisible();
});
