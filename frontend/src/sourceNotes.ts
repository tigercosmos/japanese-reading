const missingVerse = new Set([
  "6e62cef95969a0", "4b298baf4ebbc3",
  "2fe161d55c92cd",
  "4985f939591a7f",
  "88e7b04bb03dff", "2bace9dea24463",
  "9693856e533425", "fb42b31d79b275",
  "294b92a6808783",
  "817b108b647f8d",
  "8afa2a81ad5d23",
  "402f2223fab99c",
  "6f1e7f39821acc", "588357e965f5ed", "e58f388c2bc721", "c4257e3a2b0b53",
  "0f3313860627cc", "3c8e547e39650b", "16debc9414b3d3", "6b0bd2ae88ca70",
  "58e7310fb00d95",
  "4fdbc278a7d2ee", "a5e86342c2d8db", "10766e733cb938", "44214e0e8b15ef",
  "013e13e6dbee04", "ec5e3141f4e1e7", "9257d9053f7bf2", "1ee0a05135b105",
  "d3d1dca2b043dd", "f01b17e6608a5d", "bef060048821db",
  "4939ec498f4bfb", "67b61e1b7f53b5", "e85cb1deab63ad", "b783aae3df5d03",
  "262a69129378d9", "955b59e2754d9a",
  "1b0a3a92dca1d7", "c83872d273977f",
  "3846637ed96cf0", "77069886500b6c",
  "871d3b67da3dd2", "fcedd027eb8b6e", "11d231fb2181e3", "390267a213669b",
  "c2e7678870860d", "d339ebdcfeede4",
  "4a25489e77effb", "d850fdadf7d9f0", "409e588bf0654e",
  "b78f930388bf00", "6c6fd587973ca2", "1ca2b9cc0a9d79", "689c9f2ae8ff4e", "e64300455a9c29",
  "af0c8647dbaf6d", "19e6d3cda9f0e8", "87e6f4472dfebc", "7ca128eece8b1e",
  "2986649d7dbcb8", "60c2c7bd945fcd", "07fa8f81c119bb", "d7a7e44f99a9ea",
]);

const details: Record<string, string> = {
  "66c1511aa43530": "第 47 句原文寫作新衛門，譯文依前後對話將獄中的說話者譯為浪之介。",
  "c2a98c1e5fe939": "故事末句與前文的人名拼法有出入，兩處指的是同一個孩子。",
  "17baf614527a47": "第 37 句只重複了前一句的結尾，請接著上一句閱讀。",
  "b661602de8a04c": "主角的名字在原文有兩種寫法，本篇保留原有表記。",
  "1d05f113f9572d": "原文記載的等待年數與銅像落成時間不一致，譯文保留原文的說法。",
  "21523316dc04c2": "原文兩句歡呼中的村名與前文不一致，譯文保留村名並附註。",
  "83c2d8b1cec68c": "原文的長度換算有誤，本篇已將約一百八十公分對應到六尺。",
  "604bfca43f309e": "原文重複了一段小母牛的對話，本篇保留原有順序。",
};

export function sourceNote(id: string) {
  return missingVerse.has(id) ? "本機版本缺少部分引文、歌詞或音效文字，請參閱原文。" : details[id];
}
