/**
 * Shrink photos in the browser before upload.
 *
 * Phone photos are often 4-8 MB, and the hosting platform refuses request bodies over 4.5 MB.
 * The server re-encodes every photo to at most 1600 px anyway, so sending more is wasted data
 * (and slow on mobile networks). Files that can't be decoded are sent untouched so the server
 * can give its usual error message.
 */

const MAX_SIDE = 1600; // matches MAIN_MAX_SIDE in backend/reports/images.py
const QUALITY = 0.85;
const PHOTO_FIELDS = new Set(["photos", "photo"]);

export async function shrinkPhoto(file: File): Promise<File> {
  if (!file.type.startsWith("image/") || typeof createImageBitmap !== "function") return file;
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return file;
  }
  try {
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return file;
    ctx.drawImage(bitmap, 0, 0, width, height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", QUALITY));
    if (!blob || (scale === 1 && blob.size >= file.size)) return file;
    const name = file.name.replace(/\.[^.]+$/, "") + ".jpg";
    return new File([blob], name, { type: "image/jpeg", lastModified: file.lastModified });
  } finally {
    bitmap.close();
  }
}

/** A copy of `form` with every photo field shrunk. */
export async function withShrunkPhotos(form: FormData): Promise<FormData> {
  const out = new FormData();
  for (const [key, value] of form.entries()) {
    if (PHOTO_FIELDS.has(key) && value instanceof File && value.size > 0) {
      out.append(key, await shrinkPhoto(value));
    } else {
      out.append(key, value);
    }
  }
  return out;
}
