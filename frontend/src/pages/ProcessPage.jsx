import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { IconChevronLeft, IconZoomIn, IconZoomOut } from '@tabler/icons-react';
import { api } from '../api/client';
import ProcessMap from '../components/process/ProcessMap';
import StageInfo from '../components/process/StageInfo';
import { useDelayedLoadingText } from '../hooks/useDelayedLoadingText';

const ZOOMS = [0.3, 0.45, 0.6, 0.8, 1, 1.25];

/** A business process as a map, the whole window wide. View only. */
export default function ProcessPage() {
  const { name } = useParams();
  const navigate = useNavigate();
  const map = useRef(null);
  const [graph, setGraph] = useState(null);
  const [error, setError] = useState(null);
  const [zoomStep, setZoomStep] = useState(ZOOMS.indexOf(1));
  const [selected, setSelected] = useState(null);
  const showLoadingText = useDelayedLoadingText(!graph);

  useEffect(() => {
    api.getProcessGraph(name).then(setGraph, err => setError(err.message));
  }, [name]);

  function openStage(key) {
    setSelected(key);
    map.current.showStage(key);
  }

  if (error) return <div className="error">{error}</div>;
  if (!graph) return <div className="loading">{showLoadingText ? 'Завантаження...' : ''}</div>;

  const roleCount = new Set(graph.stages.map(s => s.role)).size;

  return (
    <div className="page page--wide">
      <div className="tbar">
        <button className="btn-bk" onClick={() => navigate('/admin?tab=processes')} aria-label="Назад">
          <IconChevronLeft size={20} />
        </button>
        <div className="pmap-title">
          <div className="pmap-name">{graph.name}</div>
          <div className="pmap-meta">Етапів: {graph.stages.length} · Ролей: {roleCount}</div>
        </div>
        <button
          className="ib"
          aria-label="Зменшити"
          disabled={zoomStep === 0}
          onClick={() => setZoomStep(zoomStep - 1)}
        >
          <IconZoomOut size={20} />
        </button>
        <button
          className="ib"
          aria-label="Збільшити"
          disabled={zoomStep === ZOOMS.length - 1}
          onClick={() => setZoomStep(zoomStep + 1)}
        >
          <IconZoomIn size={20} />
        </button>
      </div>

      <ProcessMap ref={map} graph={graph} zoom={ZOOMS[zoomStep]} selected={selected} onSelect={setSelected} />
      {selected && (
        <StageInfo graph={graph} stageKey={selected} onOpen={openStage} onClose={() => setSelected(null)} />
      )}
    </div>
  );
}
