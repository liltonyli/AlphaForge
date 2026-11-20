export type IconName = 'overview' | 'health' | 'portfolio' | 'strategies' | 'trading' | 'arrow' | 'shield' | 'layers' | 'menu' | 'close';
const paths: Record<IconName, string> = {
  overview: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  health: 'M3 12h4l3-8 4 16 3-8h4',
  portfolio: 'M3 7h18v13H3z M8 7V4h8v3 M3 12h18 M10 12v3h4v-3',
  strategies: 'M5 3v18 M5 6h9l4 4-4 4H5 M9 18h12',
  trading: 'M4 5h16v14H4z M8 9h8 M8 13h5',
  arrow: 'M5 12h14 M14 7l5 5-5 5',
  shield: 'M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6z M9 12l2 2 4-4',
  layers: 'M12 3l9 5-9 5-9-5z M3 12l9 5 9-5 M3 16l9 5 9-5',
  menu: 'M4 6h16 M4 12h16 M4 18h16',
  close: 'M6 6l12 12 M6 18L18 6',
};
export function Icon({ name, className = '' }: { name: IconName; className?: string }) {
  return <svg className={`icon ${className}`} width={20} height={20} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d={paths[name]} /></svg>;
}
