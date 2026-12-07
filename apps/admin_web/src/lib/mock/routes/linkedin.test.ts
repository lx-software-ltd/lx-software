import { afterEach, describe, expect, it } from "vitest";
import { state } from "./context";
import { handleLinkedIn } from "./linkedin";

const PATH = "/v1/admin/lx-software/linkedin/posts/li_hook/image";

function call(method: string, path = PATH, body?: unknown, query = ""): Response {
  const url = new URL(`http://admin.local${path}${query}`);
  return handleLinkedIn({ method, url, path, init: { body: body ? JSON.stringify(body) : undefined } }) as Response;
}

describe("linkedin mock attachments", () => {
  const saved = JSON.parse(JSON.stringify(state.linkedin)) as typeof state.linkedin;

  afterEach(() => {
    state.linkedin = JSON.parse(JSON.stringify(saved)) as typeof state.linkedin;
  });

  it("returns 404 when the extra picture is not stored", async () => {
    const missing = await call("GET", PATH, undefined, "?mediaId=med_000000000099");
    expect(missing.status).toBe(404);
    expect(await missing.json()).toEqual({ message: "No picture stored." });
    const invalid = await call("GET", PATH, undefined, "?mediaId=nope");
    expect(invalid.status).toBe(400);
  });

  it("adds the next picture after the ones that remain", async () => {
    const second = await call("POST", PATH, { contentType: "image/jpeg", dataBase64: "aa" });
    const created = (await second.json()) as { item: { media: { mediaId: string; contentType: string }[] } };
    expect(created.item.media).toHaveLength(1);
    await call("DELETE");
    const third = await call("POST", PATH, { contentType: "image/png", dataBase64: "bb" });
    const item = (await third.json()).item as { image: unknown; media: { contentType: string }[] };
    expect(item.image).toBeNull();
    expect(item.media.map((row) => row.contentType)).toEqual(["image/jpeg", "image/png"]);
  });
});
