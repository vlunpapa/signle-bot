
export enum UIStyle {
  GLASS = 'GLASS',
  BENTO = 'BENTO',
  CYBER = 'CYBER'
}

export interface BotState {
  name: string;
  filename: string;
  status: 'running' | 'paused' | 'stopped';
  lastActionTime?: string;
}

export interface InternalModule {
  name: string;
  subType: string;
  status: string;
  lastRecord: string;
}
