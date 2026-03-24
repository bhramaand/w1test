import { useState, useRef, useEffect } from 'react'
import axios from 'axios'

// ---------------------------------------------------------------------------
// Shared UI primitives
// ---------------------------------------------------------------------------

function Spinner() {
  return (
    <svg className="animate-spin h-5 w-5" viewBox="0 0 24 24">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  )
}

function StatusBadge({ status }) {
  const map = {
    pending:  'bg-white/10 text-gray-400',
    running:  'bg-blue-500/20 text-blue-300',
    done:     'bg-green-500/20 text-green-300',
    error:    'bg-red-500/20 text-red-300',
    skipped:  'bg-yellow-500/20 text-yellow-300',
  }
  const icons = {
    pending: '○',
    running: '◌',
    done:    '✓',
    error:   '✗',
    skipped: '–',
  }
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full ${map[status] ?? map.pending}`}>
      {status === 'running' ? <Spinner /> : <span>{icons[status] ?? '○'}</span>}
      {status}
    </span>
  )
}

// ---------------------------------------------------------------------------
// Quick Video tab (original Ken Burns flow)
// ---------------------------------------------------------------------------

function QuickVideoTab() {
  const [prompt, setPrompt] = useState('')
  const [loading, setLoading] = useState(false)
  const [videoUrl, setVideoUrl] = useState(null)
  const [error, setError] = useState('')
  const videoRef = useRef(null)

  const handleGenerate = async () => {
    if (!prompt.trim()) { setError('Please enter a prompt'); return }
    setLoading(true); setError(''); setVideoUrl(null)
    try {
      const res = await axios.post('/api/generate', { prompt: prompt.trim() }, {
        responseType: 'blob', timeout: 300_000,
      })
      setVideoUrl(URL.createObjectURL(res.data))
    } catch (err) {
      let msg = err.response?.statusText || 'Failed to generate video.'
      if (err.response?.data instanceof Blob) {
        try { msg = JSON.parse(await err.response.data.text()).detail } catch {}
      } else {
        msg = err.response?.data?.detail || msg
      }
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="bg-white/5 backdrop-blur-sm rounded-2xl p-6 border border-white/10">
        <label className="block text-sm font-medium text-gray-300 mb-2">
          Describe your video
        </label>
        <textarea
          className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-purple-500 resize-none"
          rows={3}
          placeholder="e.g. A cat walking on the beach at sunset, cinematic quality..."
          value={prompt}
          onChange={e => setPrompt(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !loading) { e.preventDefault(); handleGenerate() }}}
          disabled={loading}
        />
        <button
          onClick={handleGenerate}
          disabled={loading || !prompt.trim()}
          className="mt-4 w-full bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 disabled:from-gray-600 disabled:to-gray-600 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-xl transition-all duration-200 flex items-center justify-center gap-2"
        >
          {loading ? <><Spinner /> Generating 6 AI scenes...</> : 'Generate Video'}
        </button>
      </div>

      {error && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-red-300">{error}</div>
      )}

      {videoUrl && (
        <div className="bg-white/5 backdrop-blur-sm rounded-2xl p-6 border border-white/10">
          <video ref={videoRef} src={videoUrl} controls autoPlay className="w-full rounded-xl" />
          <button
            onClick={() => { const a = document.createElement('a'); a.href = videoUrl; a.download = 'ai-video.mp4'; a.click() }}
            className="mt-4 w-full bg-white/10 hover:bg-white/20 text-white font-medium py-3 px-6 rounded-xl transition-all flex items-center justify-center gap-2"
          >
            <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
            Download Video
          </button>
        </div>
      )}

      <p className="text-center text-gray-500 text-sm">
        Powered by Stable Diffusion XL · 6 scenes with Ken Burns effects · ~30–60 s
      </p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Animation Studio tab (Playwright pipeline)
// ---------------------------------------------------------------------------

const STEP_ICONS = {
  script:   '📝',
  images:   '🎨',
  animate:  '🎬',
  assemble: '✂️',
}

const STYLE_PRESETS = [
  { label: '3D Pixar',      value: '3D animated Pixar style, vibrant colors, cinematic lighting' },
  { label: 'Anime',         value: 'Studio Ghibli anime style, soft watercolor, expressive characters' },
  { label: 'Claymation',    value: 'Laika claymation style, textured surfaces, warm colors' },
  { label: 'Comic Book',    value: 'Bold comic book style, strong outlines, dynamic poses, pop art colors' },
  { label: 'Watercolor',    value: 'Soft watercolor illustration, dreamy pastel palette, loose brushstrokes' },
]

function StepRow({ step }) {
  return (
    <div className="flex items-start gap-4 p-4 bg-white/5 rounded-xl border border-white/10">
      <span className="text-2xl mt-0.5 select-none">{STEP_ICONS[step.name] ?? '⚙️'}</span>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="font-medium text-white text-sm">{step.label}</span>
          <StatusBadge status={step.status} />
        </div>
        {step.message && (
          <p className={`text-xs mt-1 ${step.status === 'error' ? 'text-red-400' : 'text-gray-400'}`}>
            {step.message}
          </p>
        )}
        {/* Artifact thumbnails (images / clip previews) */}
        {step.artifacts?.length > 0 && (
          <div className="flex gap-2 mt-2 flex-wrap">
            {step.artifacts.map((url, i) => (
              url.endsWith('.png') ? (
                <img key={i} src={url} alt={`artifact-${i}`} className="h-16 w-24 object-cover rounded-lg border border-white/10" />
              ) : (
                <video key={i} src={url} className="h-16 w-24 object-cover rounded-lg border border-white/10" muted autoPlay loop />
              )
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function AnimationStudioTab() {
  const [prompt, setPrompt]     = useState('')
  const [numScenes, setNumScenes] = useState(5)
  const [style, setStyle]       = useState(STYLE_PRESETS[0].value)
  const [taskId, setTaskId]     = useState(null)
  const [taskState, setTaskState] = useState(null)
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState('')
  const esRef = useRef(null)

  // Cleanup SSE on unmount
  useEffect(() => () => esRef.current?.close(), [])

  const startPipeline = async () => {
    if (!prompt.trim()) { setError('Please enter a story concept'); return }
    setError(''); setTaskState(null); setLoading(true)

    try {
      const { data } = await axios.post('/api/automate', {
        prompt: prompt.trim(),
        num_scenes: numScenes,
        style,
      })
      setTaskId(data.task_id)
      subscribeToTask(data.task_id)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to start pipeline.')
      setLoading(false)
    }
  }

  const subscribeToTask = (id) => {
    if (esRef.current) esRef.current.close()
    const es = new EventSource(`/api/automate/${id}/stream`)
    esRef.current = es

    es.onmessage = (e) => {
      const state = JSON.parse(e.data)
      setTaskState(state)
      if (state.status === 'done' || state.status === 'error') {
        es.close()
        setLoading(false)
      }
    }
    es.onerror = () => {
      es.close()
      setLoading(false)
    }
  }

  const isDone   = taskState?.status === 'done'
  const isError  = taskState?.status === 'error'

  return (
    <div className="space-y-6">
      {/* Inputs */}
      <div className="bg-white/5 backdrop-blur-sm rounded-2xl p-6 border border-white/10 space-y-4">
        <div>
          <label className="block text-sm font-medium text-gray-300 mb-2">Story concept</label>
          <textarea
            className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none"
            rows={3}
            placeholder="e.g. A young robot discovers music for the first time and learns to dance..."
            value={prompt}
            onChange={e => setPrompt(e.target.value)}
            disabled={loading}
          />
        </div>

        <div className="flex gap-4 flex-wrap">
          {/* Style preset */}
          <div className="flex-1 min-w-48">
            <label className="block text-sm font-medium text-gray-300 mb-2">Art style</label>
            <select
              value={style}
              onChange={e => setStyle(e.target.value)}
              disabled={loading}
              className="w-full bg-white/5 border border-white/10 rounded-xl px-3 py-2 text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              {STYLE_PRESETS.map(p => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
          </div>

          {/* Scene count */}
          <div className="w-36">
            <label className="block text-sm font-medium text-gray-300 mb-2">
              Scenes: <span className="text-indigo-400 font-bold">{numScenes}</span>
            </label>
            <input
              type="range" min={3} max={8} value={numScenes}
              onChange={e => setNumScenes(Number(e.target.value))}
              disabled={loading}
              className="w-full accent-indigo-500"
            />
          </div>
        </div>

        <button
          onClick={startPipeline}
          disabled={loading || !prompt.trim()}
          className="w-full bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 disabled:from-gray-600 disabled:to-gray-600 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-xl transition-all flex items-center justify-center gap-2"
        >
          {loading ? <><Spinner /> Pipeline running — browser will open automatically…</> : '🚀 Create Animation'}
        </button>
      </div>

      {/* Info banner */}
      {!taskState && !error && (
        <div className="bg-indigo-500/10 border border-indigo-500/20 rounded-xl p-4 text-indigo-300 text-sm space-y-1">
          <p className="font-semibold">How it works:</p>
          <p>📝 ChatGPT generates the full script &amp; scene prompts</p>
          <p>🎨 Gemini creates consistent 3D character images per scene</p>
          <p>🎬 Grok animates each image with lip-sync dialogue</p>
          <p>✂️ CapCut opens with your clips ready to polish &amp; export</p>
          <p className="text-indigo-400/70 mt-2">Make sure you are already logged in to ChatGPT, Gemini, Grok, and CapCut before starting.</p>
        </div>
      )}

      {error && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-red-300">{error}</div>
      )}

      {/* Step progress */}
      {taskState && (
        <div className="space-y-3">
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">Pipeline progress</h2>
          {taskState.steps.map(step => <StepRow key={step.name} step={step} />)}
        </div>
      )}

      {/* Final error banner */}
      {isError && taskState?.error && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-4 text-red-300">
          {taskState.error}
        </div>
      )}

      {/* Final video */}
      {isDone && (
        <div className="bg-white/5 backdrop-blur-sm rounded-2xl p-6 border border-green-500/30 space-y-4">
          <h2 className="text-green-400 font-semibold flex items-center gap-2">
            <span>✓</span> Animation complete!
          </h2>
          <video
            src={taskState.result_url}
            controls
            autoPlay
            className="w-full rounded-xl"
          />
          <div className="flex gap-3">
            <a
              href={taskState.result_url}
              download="animation.mp4"
              className="flex-1 bg-green-600/80 hover:bg-green-500/80 text-white font-medium py-3 px-4 rounded-xl transition-all flex items-center justify-center gap-2"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              Download MP4
            </a>
            <button
              onClick={() => { setTaskState(null); setTaskId(null); setLoading(false) }}
              className="flex-1 bg-white/10 hover:bg-white/20 text-white font-medium py-3 px-4 rounded-xl transition-all"
            >
              Create Another
            </button>
          </div>
          <p className="text-gray-500 text-xs text-center">
            CapCut has also been opened in the browser with your clips — add music, effects, and export at higher quality there.
          </p>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Root App
// ---------------------------------------------------------------------------

const TABS = [
  { id: 'quick',  label: '⚡ Quick Video' },
  { id: 'studio', label: '🎬 Animation Studio' },
]

export default function App() {
  const [activeTab, setActiveTab] = useState('quick')

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-purple-900 to-gray-900 text-white">
      <header className="text-center pt-12 pb-6">
        <h1 className="text-5xl font-bold bg-gradient-to-r from-purple-400 to-pink-400 bg-clip-text text-transparent">
          AI Video Generator
        </h1>
        <p className="text-gray-400 mt-3 text-lg">
          Create AI-powered videos from text — completely free
        </p>
      </header>

      <main className="max-w-3xl mx-auto px-6 pb-16">
        {/* Tab switcher */}
        <div className="flex gap-2 mb-6 bg-white/5 rounded-xl p-1 border border-white/10">
          {TABS.map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex-1 py-2.5 rounded-lg text-sm font-semibold transition-all ${
                activeTab === tab.id
                  ? 'bg-white/15 text-white shadow'
                  : 'text-gray-400 hover:text-white'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === 'quick'  && <QuickVideoTab />}
        {activeTab === 'studio' && <AnimationStudioTab />}
      </main>
    </div>
  )
}
