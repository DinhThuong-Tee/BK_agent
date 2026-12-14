// The chat's model picker (owner, 2026-11-30; docs/model_settings.md): the LLMs that are on in Cài đặt model, and
// "Tự động" (the default model, or each task's own model). The choice belongs to the conversation: it goes with every
// message (ChatRequest.model) and the server saves it; opening the conversation again shows it
// (GET /v1/models/choices?session_id=…). A model turned off on the settings page leaves the list and the chat
// goes back to "Tự động".
import { Select } from "../layout/Select";

export type ModelChoices = { active: boolean; models: { id: string; label: string; local: boolean }[]; chosen: string | null; auto: string | null };
export const AUTO = "auto";

export function ModelPicker({ choices, value, onChange, disabled }: {
  choices: ModelChoices | null; value: string; onChange: (value: string) => void; disabled?: boolean;
}) {
  if (!choices?.active || !choices.models.length) return null;
  const options = [
    { value: AUTO, label: "Tự động", hint: choices.auto ? `Theo Cài đặt model: ${choices.auto}` : "Theo Cài đặt model" },
    ...choices.models.map(model => ({ value: model.id, label: model.label })),
  ];
  const known = options.some(option => option.value === value);
  return (
    <Select className="composer-model" label="Model cho cuộc trò chuyện này" value={known ? value : AUTO} options={options}
            onChange={onChange} disabled={disabled} listWidth={300} />
  );
}
