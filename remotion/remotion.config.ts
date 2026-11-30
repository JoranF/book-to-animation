import {Config} from '@remotion/cli/config';

// Headless render on the server: JPEG frames are faster than PNG and the base video has no alpha.
Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(92);
Config.setOverwriteOutput(true);
Config.setChromiumOpenGlRenderer('swangle');
