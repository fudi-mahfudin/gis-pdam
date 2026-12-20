/** The file name of an attachment from its Content-Disposition header. */
export function attachmentName(header: string | null, extension: string): string {
  const match = header ? /filename="?([^";]+)"?/.exec(header) : null;
  return match?.[1] ?? `pdam-export.${extension}`;
}
