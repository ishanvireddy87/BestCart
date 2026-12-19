// Money is integer paise everywhere. Formatting uses only whole-number arithmetic, so a
// float can never sneak into a displayed price.

function group(digits: string): string {
  // Indian grouping: the last three digits, then pairs (1,23,456).
  if (digits.length <= 3) return digits;
  const head = digits.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return `${head},${digits.slice(-3)}`;
}

export function formatPaise(paise: number): string {
  if (!Number.isSafeInteger(paise)) {
    throw new RangeError(`not a whole number of paise: ${paise}`);
  }
  const sign = paise < 0 ? "-" : "";
  const abs = Math.abs(paise);
  const part = abs % 100;
  const rupees = (abs - part) / 100;
  return `${sign}₹${group(String(rupees))}.${String(part).padStart(2, "0")}`;
}
