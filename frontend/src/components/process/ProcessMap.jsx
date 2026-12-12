import { forwardRef, useImperativeHandle, useLayoutEffect, useMemo, useRef } from 'react';
import { IconCircleX, IconFlag, IconGitBranch } from '@tabler/icons-react';
import { useDragScroll } from '../../hooks/useDragScroll';
import { CARD_HEIGHT, CARD_WIDTH, layoutProcess } from './layout';

const ROLE_WIDTH = 128;
// Arrow colours; a parallel branch looks like an ordinary step.
const colorOf = kind => (kind === 'parallel' ? 'next' : kind);

/**
 * A process as lanes (DESIGN.md § 5): roles on the left, stages in the cells, arrows between them.
 * selected is a stage key; its arrows stand out and the others fade. ref.showStage(key) scrolls to it.
 */
const ProcessMap = forwardRef(function ProcessMap({ graph, zoom, selected, onSelect }, ref) {
  const scroller = useRef(null);
  const dragScroll = useDragScroll(scroller);
  const map = useMemo(() => layoutProcess(graph), [graph]);
  const middle = useRef(null); // the point of the map in the middle of the window, at zoom 1

  function rememberMiddle() {
    const el = scroller.current;
    middle.current = {
      x: (el.scrollLeft + el.clientWidth / 2) / zoom,
      y: (el.scrollTop + el.clientHeight / 2) / zoom,
    };
  }

  // Zoom around the middle of the window instead of the corner of the map.
  useLayoutEffect(() => {
    const el = scroller.current;
    if (middle.current) {
      el.scrollLeft = middle.current.x * zoom - el.clientWidth / 2;
      el.scrollTop = middle.current.y * zoom - el.clientHeight / 2;
    }
    rememberMiddle();
  }, [zoom]);

  useImperativeHandle(ref, () => ({
    showStage(key) {
      const card = map.cards.find(c => c.stage.key === key);
      const { clientWidth, clientHeight } = scroller.current;
      scroller.current.scrollTo({
        left: (ROLE_WIDTH + card.x + CARD_WIDTH / 2) * zoom - clientWidth / 2,
        top: (card.y + CARD_HEIGHT / 2) * zoom - clientHeight / 2,
        behavior: 'smooth',
      });
    },
  }), [map, zoom]);

  const isOn = ({ transition }) => transition.source === selected || transition.target === selected;
  // Highlighted arrows go last, so that they lie over the faded ones.
  const arrows = selected ? [...map.arrows].sort((a, b) => isOn(a) - isOn(b)) : map.arrows;

  function arrowClass(arrow) {
    const classes = ['pmap-arrow', `pmap-arrow--${colorOf(arrow.transition.kind)}`];
    if (arrow.backward) classes.push('back');
    if (selected) classes.push(isOn(arrow) ? 'on' : 'off');
    return classes.join(' ');
  }

  function cardClass(stage) {
    const classes = ['pmap-card'];
    if (stage.is_decision) classes.push('decision');
    if (stage.ends) classes.push(stage.ends);
    if (stage.key === selected) classes.push('sel');
    return classes.join(' ');
  }

  return (
    <div className="pmap" ref={scroller} onScroll={rememberMiddle} {...dragScroll} onClick={() => onSelect(null)}>
      <div className="pmap-canvas" style={{ width: ROLE_WIDTH + map.width, height: map.height, zoom }}>
        {map.lanes.map(lane => (
          <div key={lane.role} className="pmap-lane" style={{ top: lane.y, height: lane.height }}>
            <div className="pmap-role" style={{ width: ROLE_WIDTH }}>{lane.role}</div>
          </div>
        ))}

        <div className="pmap-body" style={{ left: ROLE_WIDTH, width: map.width, height: map.height }}>
          <svg className="pmap-arrows" width={map.width} height={map.height} aria-hidden="true">
            <defs>
              {['next', 'yes', 'no'].map(color => (
                <marker
                  key={color}
                  id={`pmap-head-${color}`}
                  className={`pmap-head--${color}`}
                  viewBox="0 0 8 8"
                  refX="7"
                  refY="4"
                  markerWidth="9"
                  markerHeight="9"
                  markerUnits="userSpaceOnUse"
                  orient="auto"
                >
                  <path d="M0 0L8 4L0 8Z" />
                </marker>
              ))}
            </defs>
            {arrows.map(arrow => {
              const { source, target, kind } = arrow.transition;
              const [x, y] = arrow.points[0];
              return (
                <g key={`${source}-${kind}-${target}`} className={arrowClass(arrow)}>
                  <path d={arrow.path} markerEnd={`url(#pmap-head-${colorOf(kind)})`} />
                  {arrow.label && <text x={x + 5} y={y - 4}>{arrow.label}</text>}
                </g>
              );
            })}
          </svg>

          {map.cards.map(({ stage, x, y }) => (
            <button
              key={stage.key}
              className={cardClass(stage)}
              style={{ left: x, top: y, width: CARD_WIDTH, height: CARD_HEIGHT }}
              title={stage.name}
              aria-pressed={stage.key === selected}
              onClick={event => {
                event.stopPropagation();
                onSelect(stage.key);
              }}
            >
              <span className="pmap-card-code">
                {stage.is_decision && <IconGitBranch size={13} />}
                {stage.ends === 'completed' && <IconFlag size={13} />}
                {stage.ends === 'closed' && <IconCircleX size={13} />}
                {stage.code}
              </span>
              <span className="pmap-card-name">{stage.name}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
});

export default ProcessMap;
