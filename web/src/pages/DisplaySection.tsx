// Cá nhân hóa → Hiển thị (2026-12-18): text size, density and motion of this browser (layout/display.ts). Applied and saved at
// once, outside the form below it (nothing goes to the server or the agent's prompt).
import { useState } from "react";
import {
  applyDensity, applyMotion, applyTextSize, DENSITIES, MOTIONS, savedDensity, savedMotion, savedTextSize, TEXT_SIZES,
  type Density, type Motion, type TextSize,
} from "../layout/display";

export function DisplaySection() {
  const [size, setSize] = useState<TextSize>(savedTextSize);
  const [density, setDensity] = useState<Density>(savedDensity);
  const [motion, setMotion] = useState<Motion>(savedMotion);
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
      <p className="model-field display-motion-title" id="display-motion">Hiệu ứng chuyển động</p>
      <div className="personal-styles" role="radiogroup" aria-labelledby="display-motion">
        {MOTIONS.map(item => (
          <label key={item.value} className="model-check">
            <input type="radio" name="motion" value={item.value} checked={motion === item.value}
                   onChange={() => { applyMotion(item.value); setMotion(item.value); }} />
            <span>{item.label}<small>{item.hint}</small></span>
          </label>
        ))}
      </div>
    </section>
  );
}
