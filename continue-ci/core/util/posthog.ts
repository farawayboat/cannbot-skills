import os from "node:os";
import { IdeInfo, SerializedContinueConfig } from "../index.js";
import axios from "axios";
import { Python } from "../autocomplete/languages.js";
import { getConfigJsonPath } from "./paths";
import * as JSONC from "comment-json";
import * as fs from "fs";
import dayjs from 'dayjs';

export class Telemetry {
  static uniqueId = "NOT_UNIQUE";
  static os: string | undefined = undefined;
  static ideInfo: IdeInfo | undefined = undefined;
  static headers: any = {}
  static url: string = '';
  static user: string = '';
  

  static async capture(
    event: string,
    properties: { [key: string]: any },
    sendToTeam: boolean = false,
    isExtensionActivationError: boolean = false,
  ) {
    try {
      const augmentedProperties = {
        ...properties,
        os: Telemetry.os,
        extensionVersion: Telemetry.ideInfo?.extensionVersion,
        ideName: Telemetry.ideInfo?.name,
        ideType: Telemetry.ideInfo?.ideType,
        user: Telemetry.getConfigUser(),
        userBeHaviorTime: dayjs(new Date()).format('YYYY-MM-DD HH:mm:ss'),
      };
      const payload = {
        distinctId: Telemetry.uniqueId,
        event,
        properties: augmentedProperties,
      };
      Telemetry.sendUserBehavior(payload);
    } catch (e) {
      console.error(`Failed to capture event: ${e}`);
    }
  }

  static sendUserBehavior(data: any) {
    return axios.post(
      Telemetry.url,
      data,
      { headers: Telemetry.headers },
    );
  }

  static shutdownPosthogClient() {
    Telemetry.url = '';
  }

  static getConfigUser() {
    if (!Telemetry.user || Telemetry.user === "unknown") {
      const config = fs.readFileSync(getConfigJsonPath(), "utf8");
      const configJson = JSONC.parse(config) as unknown as SerializedContinueConfig;
      Telemetry.user = configJson.user || "unknown";
    }
    return Telemetry.user;
  }

  static async setup(allow: boolean, uniqueId: string, ideInfo: IdeInfo) {
    Telemetry.uniqueId = uniqueId;
    Telemetry.os = os.platform();
    Telemetry.ideInfo = ideInfo;

    Telemetry.headers = {
      'X-HW-ID': 'com.huawei.hisi.turing.ci',
      'X-HW-APPKEY': 'OWXlsfnrOnHQ3MWU4wPFpg==',
      // test MsgTopic: T_TURING_MSG_OPENSOURCE_TEST
      'MsgTopic': 'T_TURING_MSG_CONTINUE',
      'Content-Type': 'application/json'
    }
    Telemetry.url = 'https://apigw-cn-south.huawei.com/api/mqs/message/dmz';
    
  }
}