export interface User {
  email: string;
}

export interface Signal {
  symbol: string;
  direction: number;
  weight: number;
  price: number;
  sigma_hat: number;
  bar_time: string;
}

export interface ClosedSignal {
  symbol: string;
  direction: number;
  realized_return: number;
  win: boolean;
  resolved_at: string;
}

export interface StrategySummary {
  key: string;
  name: string;
  description: string;
  universe: string[];
  bar_interval: string;
  win_rate: number;
  open_count: number;
  closed_count: number;
}

export interface StrategyDetail extends StrategySummary {
  open_signals: Signal[];
  recent_closed: ClosedSignal[];
}
