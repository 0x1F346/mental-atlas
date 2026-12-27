import { Icon } from '../icons'

interface Props {
  /** From 0. */
  page: number
  pages: number
  onPage: (page: number) => void
  /** What is paged through, for a reader: "quotes". */
  of: string
}

/** One page back, where this is, one page on. Nothing where everything fits on one page. */
export default function Pager({ page, pages, onPage, of }: Props) {
  if (pages < 2) return null
  return (
    <nav className="pager" aria-label={`Pages of ${of}`}>
      <button type="button" className="icon-button" aria-label={`Previous page of ${of}`} disabled={page === 0} onClick={() => onPage(page - 1)}>
        <Icon name="back" size={16} />
      </button>
      <span aria-live="polite">
        {page + 1} of {pages}
      </span>
      <button
        type="button"
        className="icon-button"
        aria-label={`Next page of ${of}`}
        disabled={page >= pages - 1}
        onClick={() => onPage(page + 1)}
      >
        <Icon name="arrow" size={16} />
      </button>
    </nav>
  )
}
