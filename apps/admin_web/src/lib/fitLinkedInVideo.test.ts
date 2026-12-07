import { afterEach, describe, expect, it, vi } from "vitest";
import { VIDEO_BYTE_MAX, VIDEO_BYTE_MIN, VIDEO_SOURCE_BYTE_MAX } from "./linkedinModel";
import {
  isPassThroughMp4,
  mp4MajorBrand,
  playbackDone,
  prepareLinkedInVideo,
  stallExpired,
  videoBitsPerSecond,
  VideoPrepareCancelled,
} from "./fitLinkedInVideo";

function fourcc(text: string): number[] {
  return Array.from(text.padEnd(4, " ").slice(0, 4)).map((char) => char.charCodeAt(0));
}

function box(type: string, payload: number[]): number[] {
  const size = 8 + payload.length;
  return [(size >>> 24) & 255, (size >>> 16) & 255, (size >>> 8) & 255, size & 255, ...fourcc(type), ...payload];
}

function u32bytes(value: number): number[] {
  return [(value >>> 24) & 255, (value >>> 16) & 255, (value >>> 8) & 255, value & 255];
}

function mvhd(durationSeconds: number, timescale = 1000): number[] {
  return box("mvhd", [
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    ...u32bytes(timescale),
    ...u32bytes(Math.round(durationSeconds * timescale)),
  ]);
}

function videoBytes(
  size: number,
  brand: string,
  codec: "avc1" | "hvc1" | "none" = "avc1",
  durationSeconds?: number,
): Uint8Array {
  const ftyp = box("ftyp", [...fourcc(brand), 0, 0, 0, 0]);
  const kids = [...(durationSeconds != null ? mvhd(durationSeconds) : []), ...(codec === "none" ? [] : box(codec, []))];
  const nested = kids.length ? [...ftyp, ...box("moov", kids)] : ftyp;
  const data = new Uint8Array(Math.max(size, nested.length));
  data.set(nested);
  return data.subarray(0, Math.max(size, nested.length));
}

function mvhdUnknown(timescale = 90_000): number[] {
  return box("mvhd", [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, ...u32bytes(timescale), 0xff, 0xff, 0xff, 0xff]);
}

function mvhdVersion1(durationSeconds: number, unknown = false, timescale = 1000): number[] {
  const ticks = Math.round(durationSeconds * timescale);
  const duration = unknown ? [0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff] : [0, 0, 0, 0, ...u32bytes(ticks)];
  return box("mvhd", [
    1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, ...u32bytes(timescale), ...duration,
  ]);
}

function fileWithHeader(
  size: number,
  brand: string,
  movieHeader: number[],
  codec: "avc1" | "hvc1" | "none" = "avc1",
): File {
  const ftyp = box("ftyp", [...fourcc(brand), 0, 0, 0, 0]);
  const kids = [...movieHeader, ...(codec === "none" ? [] : box(codec, []))];
  const nested = [...ftyp, ...box("moov", kids)];
  const data = new Uint8Array(Math.max(size, nested.length));
  data.set(nested);
  return new File([data], "clip.mp4", { type: "video/mp4" });
}

function videoFile(
  size: number,
  brand: string,
  name: string,
  type = "",
  codec: "avc1" | "hvc1" | "none" = "avc1",
  durationSeconds?: number,
): File {
  return new File([videoBytes(size, brand, codec, durationSeconds)], name, { type });
}

function stubObjectUrl(): void {
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:clip");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
}

describe("prepareLinkedInVideo", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("keeps an H.264 MP4 already inside the stored cap", async () => {
    const transcode = vi.fn();
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "clip.mp4", "video/mp4");
    const result = await prepareLinkedInVideo(file, {
      durationSeconds: async () => 12,
      transcode,
    });
    expect(transcode).not.toHaveBeenCalled();
    expect(result.contentType).toBe("video/mp4");
    expect(atob(result.dataBase64).length).toBe(VIDEO_BYTE_MIN);
    expect(isPassThroughMp4(videoBytes(VIDEO_BYTE_MIN, "isom"))).toBe(true);
    expect(mp4MajorBrand(videoBytes(32, "qt  "))).toBe("qt  ");
  });

  it("stores an H.264 MP4 under the cap when the video element cannot play it", async () => {
    stubObjectUrl();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("no decode"));
    const transcode = vi.fn();
    const file = videoFile(VIDEO_BYTE_MIN, "mp42", "clip.mp4", "video/mp4", "avc1", 8);
    const result = await prepareLinkedInVideo(file, { transcode });
    expect(transcode).not.toHaveBeenCalled();
    expect(result.contentType).toBe("video/mp4");
    expect(atob(result.dataBase64).length).toBe(VIDEO_BYTE_MIN);
  });

  it("rejects a stored H.264 clip under three seconds from the file header", async () => {
    stubObjectUrl();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("no decode"));
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "clip.mp4", "video/mp4", "avc1", 2);
    await expect(prepareLinkedInVideo(file)).rejects.toThrow("at least 3 seconds");
  });

  it("treats Safari iso5 H.264 as a stored MP4", () => {
    expect(isPassThroughMp4(videoBytes(VIDEO_BYTE_MIN, "iso5"))).toBe(true);
  });

  it("prepares an iPad QuickTime movie instead of storing it", async () => {
    const prepared = videoBytes(VIDEO_BYTE_MIN, "mp42");
    const transcode = vi.fn(async () => new Blob([prepared], { type: "video/mp4" }));
    const file = videoFile(120_000, "qt  ", "IMG_1234.MOV", "");
    const result = await prepareLinkedInVideo(file, {
      durationSeconds: async () => 8,
      transcode,
    });
    expect(transcode).toHaveBeenCalledOnce();
    expect(result.contentType).toBe("video/mp4");
    expect(atob(result.dataBase64).length).toBe(VIDEO_BYTE_MIN);
  });

  it("accepts the iso5 brand Safari records when the codec is not HEVC", async () => {
    const prepared = videoBytes(VIDEO_BYTE_MIN, "iso5", "none");
    const transcode = vi.fn(async () => new Blob([prepared], { type: "video/mp4" }));
    const file = videoFile(120_000, "qt  ", "IMG_1234.MOV", "video/quicktime");
    const result = await prepareLinkedInVideo(file, {
      durationSeconds: async () => 8,
      transcode,
    });
    expect(result.contentType).toBe("video/mp4");
    expect(isPassThroughMp4(videoBytes(VIDEO_BYTE_MIN, "isom", "hvc1"))).toBe(false);
    expect(isPassThroughMp4(videoBytes(VIDEO_BYTE_MIN, "mp42", "hvc1"))).toBe(false);
  });

  it("re-encodes an HEVC MP4 even when the brand looks like H.264", async () => {
    const transcode = vi.fn(async () => new Blob([videoBytes(VIDEO_BYTE_MIN, "iso5")], { type: "video/mp4" }));
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "clip.mp4", "video/mp4", "hvc1");
    await prepareLinkedInVideo(file, { durationSeconds: async () => 8, transcode });
    expect(transcode).toHaveBeenCalledOnce();
  });

  it("reads only the header of a camera clip that will be re-encoded", async () => {
    const file = videoFile(120_000, "qt  ", "IMG_1.MOV", "video/quicktime");
    const original = file.arrayBuffer.bind(file);
    let fullReads = 0;
    file.arrayBuffer = () => {
      fullReads += 1;
      return original();
    };
    await prepareLinkedInVideo(file, {
      durationSeconds: async () => 8,
      transcode: async () => new Blob([videoBytes(VIDEO_BYTE_MIN, "iso5")], { type: "video/mp4" }),
    });
    expect(fullReads).toBe(0);
  });

  it("retries once when the encoder overshoots the cap", async () => {
    const rates: number[] = [];
    const transcode = vi.fn(async (_file: File, bits: number) => {
      rates.push(bits);
      const bytes = rates.length === 1 ? videoBytes(VIDEO_BYTE_MAX + 1, "iso5") : videoBytes(VIDEO_BYTE_MIN, "iso5");
      return new Blob([bytes], { type: "video/mp4" });
    });
    const file = videoFile(120_000, "qt  ", "long.mov", "video/quicktime");
    const result = await prepareLinkedInVideo(file, { durationSeconds: async () => 60, transcode });
    expect(rates).toHaveLength(2);
    expect(rates[1]).toBeLessThan(rates[0] ?? 0);
    expect(atob(result.dataBase64).length).toBe(VIDEO_BYTE_MIN);
  });

  it("routes audio before the clip plays, and cancel stops the prepare", async () => {
    const events: string[] = [];
    const controller = new AbortController();
    class FakeAudioContext {
      createMediaElementSource() {
        events.push("route");
        return { connect() {} };
      }
      createMediaStreamDestination() {
        return { stream: { getAudioTracks: () => [] } };
      }
      close() {
        return Promise.resolve();
      }
    }
    vi.stubGlobal("AudioContext", FakeAudioContext);
    vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(function play(this: HTMLMediaElement) {
      events.push(this.muted ? "play-muted" : "play");
      controller.abort();
      return Promise.resolve();
    });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:clip");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const file = videoFile(120_000, "qt  ", "IMG_9.MOV", "video/quicktime");
    await expect(prepareLinkedInVideo(file, { signal: controller.signal })).rejects.toBeInstanceOf(VideoPrepareCancelled);
    expect(events).toEqual(["route", "play"]);
  });

  it("rejects a clip LinkedIn will not take", async () => {
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "short.mp4", "video/mp4");
    await expect(
      prepareLinkedInVideo(file, { durationSeconds: async () => 2, transcode: async () => new Blob() }),
    ).rejects.toThrow("at least 3 seconds");
    const movie = videoFile(120_000, "qt  ", "long.mov", "video/quicktime");
    await expect(
      prepareLinkedInVideo(movie, { durationSeconds: async () => 120, transcode: async () => new Blob() }),
    ).rejects.toThrow("under 90 seconds");
  });

  it("rejects a source video over the browser cap before preparing it", async () => {
    const file = videoFile(32, "qt  ", "huge.mov", "video/quicktime");
    Object.defineProperty(file, "size", { value: VIDEO_SOURCE_BYTE_MAX + 1 });
    await expect(prepareLinkedInVideo(file)).rejects.toThrow("under 80 MB");
  });

  it("re-encodes an H.264 MP4 whose brand the API will not store", async () => {
    expect(isPassThroughMp4(videoBytes(VIDEO_BYTE_MIN, "iso8"))).toBe(false);
    expect(isPassThroughMp4(videoBytes(VIDEO_BYTE_MIN, "mp71"))).toBe(false);
    const transcode = vi.fn(async () => new Blob([videoBytes(VIDEO_BYTE_MIN, "isom")], { type: "video/mp4" }));
    const file = videoFile(VIDEO_BYTE_MIN, "iso8", "clip.mp4", "video/mp4", "avc1", 8);
    await prepareLinkedInVideo(file, { transcode });
    expect(transcode).toHaveBeenCalledOnce();
  });

  it("does not upload a re-encoded file the API would reject", async () => {
    const transcode = vi.fn(async () => new Blob([videoBytes(VIDEO_BYTE_MIN, "dash")], { type: "video/mp4" }));
    const file = videoFile(120_000, "qt  ", "IMG.MOV", "video/quicktime", "avc1", 8);
    await expect(prepareLinkedInVideo(file, { durationSeconds: async () => 8, transcode })).rejects.toThrow(
      "could not be prepared",
    );
  });

  it("rejects a stored clip longer than 30 minutes from the file header", async () => {
    stubObjectUrl();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("no decode"));
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "clip.mp4", "video/mp4", "avc1", 31 * 60);
    await expect(prepareLinkedInVideo(file)).rejects.toThrow("under 30 minutes");
  });

  it("reads a player duration when the header duration is unknown", async () => {
    stubObjectUrl();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(function play(this: HTMLMediaElement) {
      Object.defineProperty(this, "readyState", { configurable: true, value: 1 });
      Object.defineProperty(this, "duration", { configurable: true, value: 8 });
      return Promise.resolve();
    });
    const transcode = vi.fn();
    for (const header of [mvhdUnknown(), mvhdVersion1(0, true)]) {
      const file = fileWithHeader(VIDEO_BYTE_MIN, "isom", header);
      const result = await prepareLinkedInVideo(file, { transcode });
      expect(result.contentType).toBe("video/mp4");
    }
    expect(transcode).not.toHaveBeenCalled();
  });

  it("stores a version-1 header duration when the video element cannot play", async () => {
    stubObjectUrl();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("no decode"));
    const file = fileWithHeader(VIDEO_BYTE_MIN, "isom", mvhdVersion1(8));
    const result = await prepareLinkedInVideo(file);
    expect(result.contentType).toBe("video/mp4");
  });

  it("does not store an H.264 MP4 when the duration is unknown and the browser cannot read it", async () => {
    stubObjectUrl();
    const realAdd = HTMLMediaElement.prototype.addEventListener;
    vi.spyOn(HTMLMediaElement.prototype, "addEventListener").mockImplementation(function listen(
      this: HTMLMediaElement,
      type: string,
      listener: EventListenerOrEventListenerObject,
      options?: boolean | AddEventListenerOptions,
    ) {
      realAdd.call(this, type, listener, options);
      if (type === "loadedmetadata") queueMicrotask(() => this.dispatchEvent(new Event("error")));
    });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("no decode"));
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "clip.mp4", "video/mp4");
    await expect(prepareLinkedInVideo(file)).rejects.toThrow("could not be read");
  });

  it("names HEVC when this browser cannot decode the clip", async () => {
    stubObjectUrl();
    vi.stubGlobal(
      "MediaRecorder",
      class {
        static isTypeSupported() {
          return true;
        }
      },
    );
    const realAdd = HTMLMediaElement.prototype.addEventListener;
    vi.spyOn(HTMLMediaElement.prototype, "addEventListener").mockImplementation(function listen(
      this: HTMLMediaElement,
      type: string,
      listener: EventListenerOrEventListenerObject,
      options?: boolean | AddEventListenerOptions,
    ) {
      realAdd.call(this, type, listener, options);
      if (type === "loadedmetadata") queueMicrotask(() => this.dispatchEvent(new Event("error")));
    });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("no decode"));
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "clip.mp4", "video/mp4", "hvc1", 8);
    await expect(prepareLinkedInVideo(file)).rejects.toThrow("HEVC");
  });

  it("stops playback before reading a clip that will be stored unchanged", async () => {
    stubObjectUrl();
    const events: string[] = [];
    vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => {
      events.push("play");
      return Promise.resolve();
    });
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {
      events.push("pause");
    });
    const file = videoFile(VIDEO_BYTE_MIN, "isom", "clip.mp4", "video/mp4", "avc1", 8);
    const original = file.arrayBuffer.bind(file);
    file.arrayBuffer = () => {
      events.push("read");
      return original();
    };
    await prepareLinkedInVideo(file);
    expect(events).toEqual(["play", "pause", "read"]);
  });

  it("sizes a portrait clip from the picture", async () => {
    stubObjectUrl();
    const created: HTMLCanvasElement[] = [];
    const realCreate = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation(((tag: string) => {
      const el = realCreate(tag);
      if (tag === "canvas") {
        const canvas = el as HTMLCanvasElement;
        canvas.getContext = (() => ({ drawImage() {} })) as typeof canvas.getContext;
        canvas.captureStream = (() => ({
          getAudioTracks: () => [],
          getVideoTracks: () => [{ kind: "video" }],
        })) as unknown as HTMLCanvasElement["captureStream"];
        created.push(canvas);
      }
      return el;
    }) as typeof document.createElement);
    class FakeRecorder {
      state = "inactive";
      ondataavailable: ((event: { data: Blob }) => void) | null = null;
      onerror: (() => void) | null = null;
      onstop: (() => void) | null = null;
      static isTypeSupported(type: string) {
        return type === "video/mp4";
      }
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob([videoBytes(VIDEO_BYTE_MIN, "isom")]) });
        this.onstop?.();
      }
    }
    vi.stubGlobal("MediaRecorder", FakeRecorder);
    const realAdd = HTMLMediaElement.prototype.addEventListener;
    vi.spyOn(HTMLMediaElement.prototype, "addEventListener").mockImplementation(function listen(
      this: HTMLMediaElement,
      type: string,
      listener: EventListenerOrEventListenerObject,
      options?: boolean | AddEventListenerOptions,
    ) {
      realAdd.call(this, type, listener, options);
      if (type === "loadedmetadata") {
        Object.defineProperty(this, "videoWidth", { configurable: true, value: 1080 });
        Object.defineProperty(this, "videoHeight", { configurable: true, value: 1920 });
        queueMicrotask(() => this.dispatchEvent(new Event("loadedmetadata")));
      }
    });
    const clock = ["duration", "currentTime", "ended", "paused"] as const;
    const previous = clock.map((key) => Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, key));
    Object.defineProperty(HTMLMediaElement.prototype, "duration", { configurable: true, get: () => 8 });
    Object.defineProperty(HTMLMediaElement.prototype, "currentTime", {
      configurable: true,
      get: () => 8,
      set() {},
    });
    Object.defineProperty(HTMLMediaElement.prototype, "ended", { configurable: true, get: () => true });
    Object.defineProperty(HTMLMediaElement.prototype, "paused", { configurable: true, get: () => false });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    try {
      const file = videoFile(120_000, "qt  ", "IMG.MOV", "video/quicktime", "avc1", 8);
      await prepareLinkedInVideo(file);
      expect(created[0]?.width).toBe(404);
      expect(created[0]?.height).toBe(720);
    } finally {
      clock.forEach((key, index) => {
        const desc = previous[index];
        if (desc) Object.defineProperty(HTMLMediaElement.prototype, key, desc);
      });
    }
  });

  it("asks for an MP4 when this browser cannot prepare a camera video", async () => {
    const file = videoFile(120_000, "qt  ", "IMG_9.MOV", "video/quicktime");
    await expect(prepareLinkedInVideo(file, { durationSeconds: async () => 6 })).rejects.toThrow(
      "Export an MP4 under 3 MB",
    );
  });
});

describe("videoBitsPerSecond", () => {
  it("keeps the audio inside the stored cap", () => {
    expect(VIDEO_BYTE_MAX).toBe(3_000_000);
    expect(videoBitsPerSecond(10)).toBe(1_200_000);
    expect(videoBitsPerSecond(30)).toBe(496_000);
    expect(videoBitsPerSecond(60)).toBe(216_000);
    expect(videoBitsPerSecond(90)).toBe(122_666);
    for (const seconds of [60, 90]) {
      const bytes = ((videoBitsPerSecond(seconds) + 64_000) * seconds) / 8;
      expect(bytes).toBeLessThanOrEqual(VIDEO_BYTE_MAX * 0.7);
    }
  });

  it("does not finish a clip early while the tab is hidden", () => {
    expect(stallExpired(30_000, true)).toBe(false);
    expect(stallExpired(30_000, false)).toBe(true);
    expect(playbackDone(1, 90, false)).toBe(false);
    expect(playbackDone(89.96, 90, false)).toBe(true);
  });
});
