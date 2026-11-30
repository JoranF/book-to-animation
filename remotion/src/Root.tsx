import {Composition} from 'remotion';
import {Short, ShortProps} from './Short';

// Length, size and fps come from the props (b2a/overlay.py writes them per Short).
const preview: ShortProps = {
  video: 'base.mp4',
  font: 'font.ttf',
  duration: 6,
  fps: 30,
  width: 540,
  height: 960,
  hook: "I'm twenty-four and I'm already losing.",
  title: "You're not behind. There is no race.",
  part: null,
  parts: null,
  words: [
    {text: "I'm", start: 0.2, end: 0.4},
    {text: 'twenty-four', start: 0.4, end: 1.0},
    {text: 'and', start: 1.0, end: 1.2},
    {text: "I'm", start: 1.2, end: 1.4},
    {text: 'already', start: 1.4, end: 1.9},
    {text: 'losing.', start: 1.9, end: 2.6},
  ],
  lines: [{start: 0, end: 3, speaker: 'youth', label: 'YOUTH'}],
};

export const Root: React.FC = () => (
  <Composition
    id="Short"
    component={Short}
    defaultProps={preview}
    durationInFrames={Math.round(preview.duration * preview.fps)}
    fps={preview.fps}
    width={preview.width}
    height={preview.height}
    calculateMetadata={({props}) => ({
      durationInFrames: Math.max(1, Math.round(props.duration * props.fps)),
      fps: props.fps,
      width: props.width,
      height: props.height,
    })}
  />
);
