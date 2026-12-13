export interface ListenPreferencePort {
  read(): Promise<boolean>;
  save(autoActivate: boolean): Promise<boolean>;
}
