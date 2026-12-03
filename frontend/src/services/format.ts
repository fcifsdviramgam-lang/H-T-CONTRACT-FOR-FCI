export function localDate(now = new Date()): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function paise(value: string | number): bigint {
  const text = String(value);
  if (!/^-?\d+(\.\d{1,2})?$/.test(text)) throw new Error("Invalid monetary value.");
  const [whole, fraction = ""] = text.replace("-", "").split(".");
  return (BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"))) * (text.startsWith("-") ? -1n : 1n);
}

function decimal(value: bigint): string {
  const magnitude = value < 0n ? -value : value;
  return `${value < 0n ? "-" : ""}${magnitude / 100n}.${String(magnitude % 100n).padStart(2, "0")}`;
}

export function subtractMoney(total: string, paid: string): string {
  return decimal(paise(total) - paise(paid));
}

export function formatMoney(value: string | number): string {
  const text = decimal(paise(value));
  const [whole, fraction] = text.split(".");
  return `${BigInt(whole).toLocaleString("en-IN")}.${fraction}`;
}
