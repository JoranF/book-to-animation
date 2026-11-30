import React, {useEffect, useState} from 'react';
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  interpolate,
  OffthreadVideo,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

export type Word = {text: string; start: number; end: number};
export type Line = {start: number; end: number; speaker: string; label: string | null};

export type ShortProps = {
  video: string; // file in the public dir: the Blender scenes with CRT look, voice, music, no captions
  font: string; // the project's pixel font (Press Start 2P)
  duration: number; // seconds
  fps: number;
  width: number;
  height: number;
  hook: string;
  title: string;
  part: number | null;
  parts: number | null;
  words: Word[];
  lines: Line[];
};

const YELLOW = '#FFE500';
const FONT = 'B2APixel';
// one colour per speaker, the same speaker always gets the same one
const SPEAKER_COLORS = ['#FF5A5F', '#3EC1FF', '#7CDB4A', '#FF9F1C', '#C77DFF', '#2EC4B6'];

const colorFor = (speaker: string) => {
  let h = 0;
  for (const c of speaker) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return SPEAKER_COLORS[h % SPEAKER_COLORS.length];
};

// Same chunking as render.caption_chunks: max 3 words / 13 characters, never across a sentence end.
const chunkWords = (words: Word[], maxWords = 3, maxChars = 13): Word[][] => {
  const chunks: Word[][] = [];
  let current: Word[] = [];
  for (const raw of words) {
    const text = raw.text.trim();
    if (!text || /^\[.*\]$/.test(text)) continue; // ElevenLabs audio tags like [sighs]
    const word = {...raw, text};
    const length = current.reduce((n, w) => n + w.text.length + 1, 0) + text.length;
    if (current.length && (current.length >= maxWords || length > maxChars)) {
      chunks.push(current);
      current = [];
    }
    current.push(word);
    if (/[.?!:]["')]*$/.test(text)) {
      chunks.push(current);
      current = [];
    }
  }
  if (current.length) chunks.push(current);
  return chunks;
};

const outline = (px: number): React.CSSProperties => ({
  WebkitTextStroke: `${px}px #000`,
  paintOrder: 'stroke fill',
  textShadow: `0 ${px * 0.7}px 0 rgba(0,0,0,0.75)`,
});

const useFont = (file: string) => {
  const [handle] = useState(() => delayRender('pixel font'));
  useEffect(() => {
    const face = new FontFace(FONT, `url(${staticFile(file)})`);
    face
      .load()
      .then((loaded) => {
        document.fonts.add(loaded);
        continueRender(handle);
      })
      .catch(() => continueRender(handle)); // fall back to the system font rather than hang
  }, [file, handle]);
};

const ProgressBar: React.FC<{lines: Line[]; duration: number}> = ({lines, duration}) => {
  const frame = useCurrentFrame();
  const {fps, width} = useVideoConfig();
  const t = frame / fps;
  const h = Math.round(width / 90);
  return (
    <div style={{position: 'absolute', top: 0, left: 0, right: 0, height: h, background: 'rgba(0,0,0,0.45)'}}>
      <div style={{width: `${Math.min(100, (100 * t) / duration)}%`, height: '100%', background: YELLOW}} />
      {lines.slice(1).map((l, i) => (
        <div
          key={i}
          style={{position: 'absolute', top: 0, bottom: 0, left: `${(100 * l.start) / duration}%`, width: 2, background: 'rgba(0,0,0,0.6)'}}
        />
      ))}
    </div>
  );
};

const HookCard: React.FC<{hook: string; until: number}> = ({hook, until}) => {
  const frame = useCurrentFrame();
  const {fps, width} = useVideoConfig();
  const t = frame / fps;
  if (t > until + 0.4) return null;
  const enter = spring({frame, fps, config: {damping: 11, stiffness: 180, mass: 0.6}});
  const leave = interpolate(t, [until, until + 0.35], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const chars = Math.max(...hook.toUpperCase().split(' ').map((w) => w.length), 8);
  const size = Math.min(width / 20, (width * 0.8) / chars);
  return (
    <div
      style={{
        position: 'absolute',
        top: width * 0.09,
        left: width * 0.06,
        right: width * 0.06,
        display: 'flex',
        justifyContent: 'center',
        transform: `translateY(${(1 - enter) * -width * 0.25 - leave * width * 0.3}px) rotate(${-2 + enter * 1}deg) scale(${0.7 + 0.3 * enter})`,
        opacity: 1 - leave,
      }}
    >
      <div
        style={{
          background: '#111',
          border: `${Math.round(width / 135)}px solid ${YELLOW}`,
          boxShadow: `${width / 70}px ${width / 70}px 0 rgba(0,0,0,0.7)`,
          padding: `${size * 0.8}px ${size * 0.7}px`,
          fontFamily: FONT,
          fontSize: size,
          lineHeight: 1.5,
          color: '#fff',
          textAlign: 'center',
        }}
      >
        {hook.toUpperCase()}
      </div>
    </div>
  );
};

const SpeakerTag: React.FC<{line: Line | undefined; top: number}> = ({line, top}) => {
  const frame = useCurrentFrame();
  const {fps, width} = useVideoConfig();
  if (!line || !line.label) return null;
  const local = frame - Math.round(line.start * fps);
  const enter = spring({frame: local, fps, config: {damping: 14, stiffness: 200}});
  const size = width / 34;
  const color = colorFor(line.speaker);
  return (
    <div
      style={{
        position: 'absolute',
        top,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        transform: `translateX(${(1 - enter) * -width * 0.4}px)`,
        opacity: enter,
      }}
    >
      <div
        style={{
          fontFamily: FONT,
          fontSize: size,
          color: '#111',
          background: color,
          padding: `${size * 0.55}px ${size * 0.8}px`,
          boxShadow: `${size * 0.3}px ${size * 0.3}px 0 #000`,
        }}
      >
        {line.label}
      </div>
    </div>
  );
};

const Captions: React.FC<{chunks: Word[][]; top: number}> = ({chunks, top}) => {
  const frame = useCurrentFrame();
  const {fps, width} = useVideoConfig();
  const t = frame / fps;
  const index = chunks.findIndex((c, i) => {
    const next = chunks[i + 1];
    const end = next && next[0].start - c[c.length - 1].end < 0.6 ? next[0].start : c[c.length - 1].end + 0.25;
    return t >= c[0].start && t < end;
  });
  if (index < 0) return null;
  const chunk = chunks[index];
  const local = frame - Math.round(chunk[0].start * fps);
  const enter = spring({frame: local, fps, config: {damping: 12, stiffness: 260, mass: 0.5}});
  const chars = chunk.reduce((n, w) => n + w.text.length, 0) + chunk.length - 1;
  const size = Math.max(width / 26, Math.min(width / 13, (width * 0.88) / chars));
  return (
    <div
      style={{
        position: 'absolute',
        top,
        left: width * 0.04,
        right: width * 0.04,
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: 'center',
        gap: `${size * 0.25}px ${size * 0.55}px`,
        transform: `translateY(${(1 - enter) * size * 0.8}px) scale(${0.85 + 0.15 * enter})`,
        opacity: Math.min(1, enter * 1.6),
      }}
    >
      {chunk.map((w, i) => {
        const active = t >= w.start && (i + 1 < chunk.length ? t < chunk[i + 1].start : true);
        const spoken = t >= w.start;
        const pop = spring({frame: frame - Math.round(w.start * fps), fps, config: {damping: 10, stiffness: 320, mass: 0.4}});
        const scale = active ? 1 + 0.18 * (1 - pop) + 0.06 : 1;
        return (
          <span
            key={i}
            style={{
              fontFamily: FONT,
              fontSize: size,
              lineHeight: 1.25,
              color: active ? YELLOW : '#fff',
              opacity: spoken ? 1 : 0.55,
              transform: `scale(${scale}) rotate(${active ? -2 : 0}deg)`,
              display: 'inline-block',
              ...outline(size * 0.22),
            }}
          >
            {w.text.toUpperCase()}
          </span>
        );
      })}
    </div>
  );
};

const PartBadge: React.FC<{part: number | null; parts: number | null; duration: number}> = ({part, parts, duration}) => {
  const frame = useCurrentFrame();
  const {fps, width} = useVideoConfig();
  if (!part || !parts || parts < 2) return null;
  const t = frame / fps;
  const size = width / 40;
  const cta = part < parts && t > duration - 2.2;
  const pulse = cta ? 1 + 0.06 * Math.sin(t * 10) : 1;
  return (
    <div
      style={{
        position: 'absolute',
        top: width * 0.05,
        right: width * 0.05,
        fontFamily: FONT,
        fontSize: cta ? size * 1.3 : size,
        color: '#111',
        background: YELLOW,
        padding: `${size * 0.5}px ${size * 0.7}px`,
        boxShadow: `${size * 0.3}px ${size * 0.3}px 0 #000`,
        transform: `scale(${pulse})`,
        transformOrigin: 'top right',
      }}
    >
      {cta ? `PART ${part + 1} NEXT >` : `PART ${part}/${parts}`}
    </div>
  );
};

export const Short: React.FC<ShortProps> = (props) => {
  useFont(props.font);
  const frame = useCurrentFrame();
  const {fps, height} = useVideoConfig();
  const t = frame / fps;
  const chunks = React.useMemo(() => chunkWords(props.words), [props.words]);
  // the hook card stays up while the hook line is spoken (at least 2 s, at most 3.5 s)
  const hookUntil = Math.min(3.5, Math.max(2, props.lines[0]?.end ?? 2.5));
  const line = props.lines.find((l) => t >= l.start && t < l.end);
  // captions sit in the lower middle, above the Shorts/TikTok buttons and description
  const captionTop = height * 0.6;
  return (
    <AbsoluteFill style={{backgroundColor: '#000'}}>
      <OffthreadVideo src={staticFile(props.video)} />
      <ProgressBar lines={props.lines} duration={props.duration} />
      <SpeakerTag line={line} top={captionTop - height * 0.07} />
      <Captions chunks={chunks} top={captionTop} />
      <HookCard hook={props.hook} until={hookUntil} />
      <PartBadge part={props.part} parts={props.parts} duration={props.duration} />
    </AbsoluteFill>
  );
};
