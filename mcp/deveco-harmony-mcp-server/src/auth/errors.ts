export class LoginCancelledError extends Error {
  constructor(message = "Login cancelled by user") {
    super(message);
    this.name = "LoginCancelledError";
  }
}

export class UnsupportedRegionError extends Error {
  constructor(message = "Unsupported region") {
    super(message);
    this.name = "UnsupportedRegionError";
  }
}
