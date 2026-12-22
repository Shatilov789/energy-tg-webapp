import { DEADLINE_PRESETS, monthsFromToday, todayIso } from '../deadline';

/** The deadline field: quick picks «1 / 3 / 6 міс» fill the date, which can be edited by hand. */
export default function DeadlinePicker({ value, onChange }) {
  return (
    <>
      <div className="seg seg--form" role="radiogroup" aria-label="Швидкий вибір терміну">
        {DEADLINE_PRESETS.map(({ months, label }) => {
          const date = monthsFromToday(months);
          return (
            <button
              key={months}
              role="radio"
              aria-checked={value === date}
              className={`seg-btn${value === date ? ' on' : ''}`}
              onClick={() => onChange(date)}
            >
              {label}
            </button>
          );
        })}
      </div>
      <input
        className="finp deadline-date"
        type="date"
        min={todayIso()}
        value={value}
        onChange={e => onChange(e.target.value)}
        aria-label="Дата терміну"
      />
    </>
  );
}
