/** The question an answer was written to, so that its words can be understood later. */
export default function AskedAs({ question }: { question: string }) {
  return (
    <p className="asked-as">
      <span className="muted">You were asked:</span> {question}
    </p>
  )
}
