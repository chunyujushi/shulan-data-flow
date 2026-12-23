import {
  Document,
  Packer,
  Paragraph,
  TextRun,
  ImageRun,
  HeadingLevel,
} from "docx";
export async function exportReport(result: any, d: any) {
  const lines: string[] = result.report.split("\n\n");
  const canvas =
    document.querySelector<HTMLCanvasElement>(".flowReport canvas");
  const chart =
    canvas && canvas.width
      ? new Paragraph({
          children: [
            new ImageRun({
              type: "png",
              data: await (
                await fetch(canvas.toDataURL("image/png"))
              ).arrayBuffer(),
              transformation: {
                width: 550,
                height: Math.max(
                  100,
                  Math.min(340, (550 * canvas.height) / canvas.width),
                ),
              },
            }),
          ],
        })
      : null;
  const page = new Document({
    sections: [
      {
        children: [
          new Paragraph({ heading: HeadingLevel.TITLE, text: lines[0] }),
          new Paragraph({ text: lines[1], spacing: { after: 250 } }),
          new Paragraph({
            heading: HeadingLevel.HEADING_1,
            text: "处理步骤与输出行数",
          }),
          ...lines
            .slice(2, 2 + result.trace.length)
            .map((text) => new Paragraph({ text })),
          ...(chart ? [chart] : []),
          new Paragraph({ heading: HeadingLevel.HEADING_1, text: "字段概览" }),
          ...lines
            .slice(2 + result.trace.length)
            .map(
              (text) =>
                new Paragraph({
                  children: [new TextRun({ text, size: 21 })],
                  spacing: { after: 110 },
                }),
            ),
        ],
      },
    ],
  });
  const a = document.createElement("a");
  a.download = d.name + "-数据处理报告.docx";
  a.href = URL.createObjectURL(await Packer.toBlob(page));
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
