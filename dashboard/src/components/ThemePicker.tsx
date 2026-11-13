import { zh } from '../locales/zh-CN.js';
import type { ThemePreference } from '../preferences.js';

export function ThemePicker({ value, onChange }: { value: ThemePreference; onChange: (value: ThemePreference) => void }) {
  return <fieldset className="theme-picker"><legend>{zh.theme}</legend><div>{(['system', 'light', 'dark'] as const).map((theme) => <label key={theme}><input type="radio" name="theme" value={theme} checked={value === theme} onChange={() => onChange(theme)} /><span>{zh.themeOptions[theme]}</span></label>)}</div></fieldset>;
}
