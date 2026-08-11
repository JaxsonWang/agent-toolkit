export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return String(error);
}

export function toolError(error: unknown, suggestion?: string) {
  const text = [`Error: ${errorMessage(error)}`, suggestion ? `Suggestion: ${suggestion}` : undefined]
    .filter(Boolean)
    .join("\n");
  return {
    isError: true,
    content: [{ type: "text" as const, text }],
  };
}
