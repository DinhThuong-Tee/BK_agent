// Cá nhân hóa → Hiển thị (2026-12-18): text size and density of this browser (layout/display.ts). Applied and saved at
// once, outside the form above (nothing goes to the server or the agent's prompt).
import { useState } from "react";
import {
  applyDensity, applyTextSize, DENSITIES, savedDensity, savedTextSize, TEXT_SIZES, type Density, type TextSize,
} from "../layout/display";

export function DisplaySection() {
  const [size, setSize] = useState<TextSize>(savedTextSize);
  const [density, setDensity] = useState<Density>(savedDensity);
  return (
    <section className="model-card display-settings" aria-labelledby="display-title">
      <h2 id="display-title">Hiển thị</h2>
      <p className="model-small">Chỉ áp dụng trên máy này, có hiệu lực ngay. Cũng đổi được bằng Ctrl+K.</p>
      <div className="model-field" role="radiogroup" aria-label="Cỡ chữ">Cỡ chữ
        <div className="display-options">
          {TEXT_SIZES.map(item => (
            <button key={item.value} type="button" role="radio" aria-checked={size === item.value} data-size={item.value}
                    onClick={() => { applyTextSize(item.value); setSize(item.value); }}>
              <span className="display-sample" aria-hidden="true">A</span>{item.label}
            </button>
          ))}
        </div>
      </div>
      <div className="personal-styles" role="radiogroup" aria-label="Độ dày đặc">
        {DENSITIES.map(item => (
          <label key={item.value} className="model-check">
            <input type="radio" name="density" value={item.value} checked={density === item.value}
                   onChange={() => { applyDensity(item.value); setDensity(item.value); }} />
            <span>{item.label}<small>{item.hint}</small></span>
          </label>
        ))}
      </div>
    </section>
  );
}
