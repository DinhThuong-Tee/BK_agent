// «Tải về» of an edited copy: the student picks the place each time.
import { useState } from "react";
import { saveCopy } from "../desktop";
import { showToast } from "../layout/popup";

export function SaveCopy({ id, name, className }: { id: string; name: string; className: string }) {
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    try {
      const place = await saveCopy(id, name);
      if (place) showToast(`Đã lưu bản sửa: ${place}`, "success");
    } catch (cause) {
      showToast((cause as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };
  return <button type="button" className={className} disabled={saving} aria-label={`Tải về: ${name}`} onClick={() => void save()}>Tải về</button>;
}
