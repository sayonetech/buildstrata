import { Global, Module } from '@nestjs/common';
import { CONFIG, loadConfig } from './config.js';

// Every module can inject the settings: `@Inject(CONFIG) config: Config`.
@Global()
@Module({
  providers: [{ provide: CONFIG, useFactory: () => loadConfig() }],
  exports: [CONFIG],
})
export class ConfigModule {}
