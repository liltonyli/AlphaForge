// The API supplies validated decimal strings, including scientific notation.
export function formatUsd(value: string) {
  const [coefficient, exponent = '0'] = value.toLowerCase().split('e');
  const [whole, fraction = ''] = coefficient.replace(/^-/, '').split('.');
  const shift = BigInt(exponent) - BigInt(fraction.length) + 2n;
  let cents = BigInt(whole + fraction);
  let rounded = false;

  if (shift >= 0n) {
    cents *= 10n ** shift;
  } else {
    const divisor = 10n ** -shift;
    const remainder = cents % divisor;
    cents /= divisor;
    rounded = remainder !== 0n;
    // Round halfway values away from zero using the unsigned magnitude.
    if (remainder * 2n >= divisor) cents += 1n;
  }

  const sign = coefficient.startsWith('-') && (cents !== 0n || rounded) ? '-' : '';
  const digits = cents.toString().padStart(3, '0');
  const dollars = digits.slice(0, -2).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return { text: `${sign}${dollars}.${digits.slice(-2)}`, rounded };
}

export function UsdAmount({ value, label, showCurrency = false }: {
  value: string;
  label: string;
  showCurrency?: boolean;
}) {
  const { text, rounded } = formatUsd(value);
  return <details className="usd-amount">
    <summary>
      <span className="usd-display">{rounded && '约 '}{text}{showCurrency && ' USD'}</span>
      <span className="sr-only">，查看{label}原始金额（USD）</span>
    </summary>
    <code className="usd-exact">{value}</code>
  </details>;
}
