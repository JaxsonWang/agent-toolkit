import http from "node:http";
import https from "node:https";
import { URL } from "node:url";
import type { HttpRequestConfig, HttpResponse, TokenCheckResponse } from "./types.js";

export class HttpClient {
  private readonly defaultTimeout = 20_000;
  private readonly defaultHeaders: Record<string, string> = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "accept-language": "zh-CN",
  };

  async get(url: string, config?: HttpRequestConfig): Promise<HttpResponse> {
    return this.request(url, "GET", config);
  }

  private request(url: string, method: string, config?: HttpRequestConfig): Promise<HttpResponse> {
    const parsedUrl = new URL(url);
    const module = parsedUrl.protocol === "https:" ? https : http;
    const searchParams = new URLSearchParams(config?.params ?? {});
    const fullUrl = searchParams.size ? `${url}?${searchParams.toString()}` : url;
    const headers = { ...this.defaultHeaders, ...(config?.headers ?? {}) };

    return new Promise((resolve, reject) => {
      const req = module.request(fullUrl, { method, headers, timeout: config?.timeout ?? this.defaultTimeout }, (res) => {
        let data = "";
        res.setEncoding("utf8");
        res.on("data", (chunk: string) => {
          data += chunk;
        });
        res.on("end", () => {
          resolve({ data, statusCode: res.statusCode ?? 0, headers: res.headers });
        });
      });
      req.on("error", reject);
      req.on("timeout", () => {
        req.destroy(new Error("Request timeout"));
      });
      req.end();
    });
  }

  parseJson(response: HttpResponse): TokenCheckResponse {
    return JSON.parse(response.data) as TokenCheckResponse;
  }
}

export const httpClient = new HttpClient();
