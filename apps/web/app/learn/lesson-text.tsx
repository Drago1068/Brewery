import { inline, parseBody } from "@/lib/academy";

function Line({ text }: { text: string }) {
  return <>{inline(text).map((part, index) => (
    part.style === "bold" ? <strong key={index}>{part.text}</strong> : part.style === "italic" ? <em key={index}>{part.text}</em> : part.text
  ))}</>;
}

/** A lesson's text. It is shown as text, never as HTML, so a pasted page cannot run anything. */
export function LessonText({ body }: { body: string }) {
  return (
    <div className="lesson-text">
      {parseBody(body).map((block, index) => {
        if (block.kind === "p") return <p key={index}><Line text={block.text} /></p>;
        if (block.kind === "heading") return <h2 key={index}><Line text={block.text} /></h2>;
        if (block.kind === "formula") return <p className="lesson-formula" key={index}>{block.text}</p>;
        if (block.kind === "table") {
          return (
            <div className="lesson-table" key={index}><table>
              <thead><tr>{block.head.map((cell, i) => <th key={i}><Line text={cell} /></th>)}</tr></thead>
              <tbody>{block.rows.map((row, r) => <tr key={r}>{row.map((cell, i) => <td key={i}><Line text={cell} /></td>)}</tr>)}</tbody>
            </table></div>
          );
        }
        const items = block.items.map((item, i) => <li key={i}><Line text={item} /></li>);
        return block.kind === "ul" ? <ul key={index}>{items}</ul> : <ol key={index}>{items}</ol>;
      })}
    </div>
  );
}
