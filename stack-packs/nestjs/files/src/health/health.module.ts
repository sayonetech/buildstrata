import { Module } from '@nestjs/common';
import { HealthController } from './health.controller.js';
import { HealthService } from './health.service.js';
import { Probes } from './probes.js';

@Module({
  controllers: [HealthController],
  providers: [HealthService, Probes],
})
export class HealthModule {}
