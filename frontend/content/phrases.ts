/** Quick phrases; ids and Chinese text mirror PHRASES in backend/ws/hub.py (checked by
 * tests/backend/test_table_assist.py). English comes from lib/i18n.ts. */
export const PHRASES: { id: string; text: string }[] = [
  { id: "hello", text: "你好" },
  { id: "luck", text: "加油" },
  { id: "nice", text: "打得好" },
  { id: "phew", text: "好險" },
  { id: "hurry", text: "快一點嘛" },
  { id: "sorry", text: "不好意思" },
  { id: "thanks", text: "謝謝" },
  { id: "again", text: "再來一局" },
];

/** What a chat line says in the reader's language: a phrase by its id, else the text itself. */
export function chatText(line: { message: string; phrase?: string }, t: (zh: string) => string): string {
  const known = PHRASES.find((p) => p.id === line.phrase);
  return known ? t(known.text) : line.message;
}
