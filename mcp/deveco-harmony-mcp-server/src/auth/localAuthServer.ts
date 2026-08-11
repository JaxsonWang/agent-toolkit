import http, { type IncomingMessage, type ServerResponse } from "node:http";
import { URL } from "node:url";
import { LoginCancelledError, UnsupportedRegionError } from "./errors.js";
import type { CallbackData } from "./types.js";

export class LocalAuthServer {
  private server: http.Server | null = null;
  private readonly callbackPath = "/callback";
  private resolveCallback: ((value: CallbackData) => void) | null = null;
  private rejectCallback: ((reason: Error) => void) | null = null;
  private timeoutId: ReturnType<typeof setTimeout> | null = null;

  constructor(
    private port: number,
    private readonly clientSecret: string,
    private readonly baseUrl: string,
    private readonly successRedirectUrl: string,
    private readonly failedRedirectUrl: string,
  ) {}

  async start(): Promise<number> {
    const portsToTry = [this.port, 34567, 34568, 34569, 34570];
    for (const port of portsToTry) {
      try {
        this.port = await this.tryPort(port);
        return this.port;
      } catch {
        if (port === portsToTry[portsToTry.length - 1]) {
          throw new Error("All auth callback ports are in use. Close other DevEco login sessions and retry.");
        }
      }
    }
    throw new Error("Failed to start auth callback server");
  }

  private tryPort(port: number): Promise<number> {
    return new Promise((resolve, reject) => {
      const server = http.createServer((req, res) => this.handleRequest(req, res));
      server.on("error", (error: NodeJS.ErrnoException) => {
        if (error.code === "EADDRINUSE") reject(new Error("Port is already in use"));
        else reject(error);
      });
      server.listen(port, "127.0.0.1", () => {
        this.server = server;
        resolve(port);
      });
    });
  }

  waitForCallback(timeout: number): Promise<CallbackData> {
    return new Promise((resolve, reject) => {
      this.resolveCallback = (value) => {
        this.clearTimer();
        resolve(value);
      };
      this.rejectCallback = (reason) => {
        this.clearTimer();
        reject(reason);
      };
      this.timeoutId = setTimeout(() => {
        this.timeoutId = null;
        this.rejectCallback?.(new Error("Callback timeout"));
      }, timeout);
    });
  }

  cancel(): void {
    this.rejectCallback?.(new LoginCancelledError());
    this.rejectCallback = null;
    this.resolveCallback = null;
    this.clearTimer();
  }

  async stop(): Promise<void> {
    this.clearTimer();
    await new Promise<void>((resolve, reject) => {
      if (!this.server) {
        resolve();
        return;
      }
      this.server.close((error) => (error ? reject(error) : resolve()));
    });
    this.server = null;
  }

  getPort(): number {
    return this.port;
  }

  private clearTimer(): void {
    if (this.timeoutId) clearTimeout(this.timeoutId);
    this.timeoutId = null;
  }

  private handleRequest(req: IncomingMessage, res: ServerResponse): void {
    const host = req.headers.host || `localhost:${this.port}`;
    const url = new URL(req.url ?? "", `http://${host}`);

    this.setCorsHeaders(res);

    if (req.method === "OPTIONS") {
      res.writeHead(204);
      res.end();
      return;
    }

    if (url.pathname !== this.callbackPath) {
      res.writeHead(404);
      res.end("Not Found");
      return;
    }

    try {
      if (req.method === "POST") {
        let body = "";
        req.on("data", (chunk) => {
          body += chunk.toString();
        });
        req.on("end", () => this.handleCallbackRequest(req, res, url.searchParams, body));
      } else {
        this.handleCallbackRequest(req, res, url.searchParams, "");
      }
    } catch (error) {
      res.writeHead(500);
      res.end("Internal Server Error");
      this.rejectCallback?.(error instanceof Error ? error : new Error(String(error)));
    }
  }

  private setCorsHeaders(res: ServerResponse): void {
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.setHeader("Access-Control-Allow-Methods", "GET,POST,OPTIONS");
    res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  }

  private parseCallbackParams(req: IncomingMessage, urlParams: URLSearchParams, body: string): URLSearchParams {
    const params = new URLSearchParams(urlParams);
    const trimmed = body.trim();
    if (!trimmed) return params;

    const contentType = String(req.headers["content-type"] || "").toLowerCase();
    if (contentType.includes("application/json")) {
      const parsed = JSON.parse(trimmed) as Record<string, unknown>;
      for (const [key, value] of Object.entries(parsed)) {
        if (value != null) params.set(key, String(value));
      }
      return params;
    }

    const bodyParams = new URLSearchParams(trimmed);
    for (const [key, value] of bodyParams) params.set(key, value);
    return params;
  }

  private handleCallbackRequest(req: IncomingMessage, res: ServerResponse, urlParams: URLSearchParams, body: string): void {
    const params = this.parseCallbackParams(req, urlParams, body);
    const code = params.get("code");
    const tempToken = params.get("tempToken");
    const siteId = params.get("siteId");
    const quit = params.get("quit");

    if (!code || code !== this.clientSecret) {
      res.writeHead(400);
      res.end("Invalid callback code");
      return;
    }

    if (quit === "true" || quit === "access_denied") {
      this.rejectCallback?.(new LoginCancelledError(quit === "access_denied" ? "Access denied by user" : "Login cancelled by user"));
      res.writeHead(302, { Location: `${this.baseUrl}/${this.failedRedirectUrl}` });
      res.end();
      return;
    }

    if (!tempToken || !siteId) {
      this.rejectCallback?.(new Error("Login callback missing tempToken or siteId"));
      res.writeHead(302, { Location: `${this.baseUrl}/${this.failedRedirectUrl}` });
      res.end();
      return;
    }

    if (siteId !== "1") {
      this.rejectCallback?.(new UnsupportedRegionError("Unsupported region"));
      res.writeHead(302, { Location: `${this.baseUrl}/${this.failedRedirectUrl}` });
      res.end();
      return;
    }

    this.resolveCallback?.({ tempToken, siteId, quit: quit ?? undefined });
    res.writeHead(302, { Location: `${this.baseUrl}/${this.successRedirectUrl}` });
    res.end();
  }
}
