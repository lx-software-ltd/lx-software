import { spawnSync } from "node:child_process";
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { DOCKER_BUNDLE_SCRIPT } from "../lib/constructs/python-lambda";

/**
 * The Docker bundling script only runs on a real `cdk deploy` (Jest synths
 * with `aws:cdk:bundling-stacks: []`), so a broken script is invisible until
 * the production deploy. Exercise it here with plain bash against a temp
 * asset directory; pip is skipped by leaving requirements.txt out.
 */
describe("DOCKER_BUNDLE_SCRIPT", () => {
  test("is newline-joined and parses as bash", () => {
    expect(DOCKER_BUNDLE_SCRIPT).toContain("PIP_DISABLE_PIP_VERSION_CHECK=1");
    expect(DOCKER_BUNDLE_SCRIPT.split("\n").length).toBeGreaterThan(5);
    const check = spawnSync("bash", ["-n", "-c", DOCKER_BUNDLE_SCRIPT], {
      encoding: "utf8",
    });
    expect(check.stderr).toBe("");
    expect(check.status).toBe(0);
  });

  test("copies handler modules and asset dirs, skips caches and requirements", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "py-bundle-"));
    const input = path.join(root, "asset-input");
    const output = path.join(root, "asset-output");
    fs.mkdirSync(path.join(input, "fonts"), { recursive: true });
    fs.mkdirSync(path.join(input, "brand", "__pycache__"), { recursive: true });
    fs.mkdirSync(path.join(input, "contracts"), { recursive: true });
    fs.mkdirSync(path.join(input, "board_data"), { recursive: true });
    fs.mkdirSync(path.join(input, "test_fixtures"), { recursive: true });
    fs.mkdirSync(path.join(input, "__pycache__"), { recursive: true });
    fs.mkdirSync(path.join(input, ".pytest_cache"), { recursive: true });
    fs.mkdirSync(output);
    fs.writeFileSync(path.join(input, "handler.py"), "def lambda_handler(e, c): return e\n");
    fs.writeFileSync(path.join(input, "board_x.py"), "");
    fs.writeFileSync(path.join(input, "test_handler.py"), "not copied");
    fs.writeFileSync(path.join(input, "receivables.sql"), "CREATE TABLE t (id int);\n");
    fs.writeFileSync(path.join(input, "top-level.json"), '{"ok":true}\n');
    fs.writeFileSync(path.join(input, "README.md"), "not copied");
    fs.writeFileSync(path.join(input, "fonts", "NotoSans-Regular.ttf"), "ttf");
    fs.writeFileSync(path.join(input, "fonts", "README.md"), "not copied");
    fs.writeFileSync(path.join(input, "brand", "logo.png"), "png");
    fs.writeFileSync(path.join(input, "brand", "test_logo.py"), "not copied");
    fs.writeFileSync(path.join(input, "brand", "__pycache__", "x.pyc"), "pyc");
    fs.writeFileSync(path.join(input, "contracts", "board.json"), "{}");
    fs.writeFileSync(
      path.join(input, "board_data", "inbound_ignore.json"),
      '{"version":1,"entries":[]}\n'
    );
    fs.writeFileSync(path.join(input, "test_fixtures", "row.json"), "{}");
    fs.writeFileSync(path.join(input, "__pycache__", "handler.cpython-312.pyc"), "pyc");

    const script = DOCKER_BUNDLE_SCRIPT.split("/asset-output").join(output);
    const run = spawnSync("bash", ["-c", script], { cwd: input, encoding: "utf8" });
    expect(run.stderr).toBe("");
    expect(run.status).toBe(0);

    const listing = fs
      .readdirSync(output, { recursive: true })
      .map(String)
      .sort();
    expect(listing).toEqual([
      "board_data",
      path.join("board_data", "inbound_ignore.json"),
      "board_x.py",
      "brand",
      path.join("brand", "logo.png"),
      "contracts",
      path.join("contracts", "board.json"),
      "fonts",
      path.join("fonts", "NotoSans-Regular.ttf"),
      "handler.py",
      "receivables.sql",
      "top-level.json",
    ]);
  });

  test("admin board_data inbound ignore file is present in the real Lambda entry", () => {
    const admin = path.resolve(__dirname, "../../lambda/admin");
    const ignorePath = path.join(admin, "board_data", "inbound_ignore.json");
    expect(fs.existsSync(ignorePath)).toBe(true);
    const parsed = JSON.parse(fs.readFileSync(ignorePath, "utf8")) as {
      entries?: Array<{ id?: string }>;
    };
    expect(Array.isArray(parsed.entries)).toBe(true);
    expect(parsed.entries?.some((row) => row.id === "evolvesprouts")).toBe(true);

    const root = fs.mkdtempSync(path.join(os.tmpdir(), "py-ignore-bundle-"));
    const output = path.join(root, "asset-output");
    fs.mkdirSync(output);
    const script = DOCKER_BUNDLE_SCRIPT.split("/asset-output").join(output);
    const run = spawnSync("bash", ["-c", script], { cwd: admin, encoding: "utf8" });
    expect(run.status).toBe(0);
    expect(
      fs.existsSync(path.join(output, "board_data", "inbound_ignore.json"))
    ).toBe(true);
  });

  test("the pip install inside the bundle script does not print an upgrade notice", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "py-pip-"));
    const input = path.join(root, "asset-input");
    const output = path.join(root, "asset-output");
    const bin = path.join(root, "bin");
    fs.mkdirSync(input);
    fs.mkdirSync(output);
    fs.mkdirSync(bin);
    fs.writeFileSync(path.join(input, "requirements.txt"), "packaging==24.2\n");
    fs.writeFileSync(path.join(input, "handler.py"), "");
    fs.writeFileSync(
      path.join(bin, "pip"),
      [
        "#!/bin/sh",
        'printf "%s\\n" "$@" > "$PIP_ARGS_FILE"',
        'case " $* " in',
        '  *" --disable-pip-version-check "*) ;;',
        "  *)",
        '    if [ "${PIP_DISABLE_PIP_VERSION_CHECK:-}" != 1 ]; then',
        '      echo "[notice] A new release of pip is available: 25.0.1 -> 26.3" >&2',
        "    fi",
        "    ;;",
        "esac",
        "exit 0",
        "",
      ].join("\n")
    );
    fs.chmodSync(path.join(bin, "pip"), 0o755);

    const script = DOCKER_BUNDLE_SCRIPT.split("/asset-output").join(output);
    const run = spawnSync("bash", ["-c", script], {
      cwd: input,
      encoding: "utf8",
      env: {
        ...process.env,
        PATH: `${bin}:${process.env.PATH ?? ""}`,
        PIP_ARGS_FILE: path.join(root, "args"),
      },
    });
    expect(run.stderr).not.toContain("[notice] A new release of pip is available");
    expect(run.status).toBe(0);
    expect(fs.readFileSync(path.join(root, "args"), "utf8")).toContain(
      "--disable-pip-version-check"
    );
    expect(fs.existsSync(path.join(output, "handler.py"))).toBe(true);
  });
});
