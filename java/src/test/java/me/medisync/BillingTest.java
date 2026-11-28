package me.medisync;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;

import java.util.Arrays;
import java.util.Collections;
import me.medisync.core.Json;
import me.medisync.models.BillingCheckRequest;
import me.medisync.models.BillingCheckRequestHistory;
import me.medisync.models.BillingCheckRequestItem;
import me.medisync.models.BillingCheckResult;
import me.medisync.models.BillingCodeDetail;
import me.medisync.models.BillingSearchRequest;
import me.medisync.models.BillingSpecialties;
import me.medisync.models.BillingSuggestRequest;
import me.medisync.models.BillingSuggestResult;
import me.medisync.models.BillingSuggestion;
import me.medisync.models.GetBillingCodeQuery;
import me.medisync.models.ListBillingBaseFeesQuery;
import me.medisync.models.ListBillingSpecialtiesQuery;
import org.junit.jupiter.api.Test;

/** Billing codes (EBM, GOÄ, UV-GOÄ) under client.coding().billing(): paths, bodies and answers. */
class BillingTest {
  private static final String SPOKEN = "Patientin klagt seit drei Wochen über Rückenschmerzen";

  private static MediSyncClient client(LocalServer server) {
    return MediSyncClient.builder().apiKey("msk_test_unit").baseUrl(server.url()).build();
  }

  @Test
  void searchPostsTheWordsInTheBodyNeverInTheUrl() throws Exception {
    try (LocalServer server = new LocalServer()) {
      server.json(200, "{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":null,\"results\":[]}");
      client(server).coding().billing().search(new BillingSearchRequest().system("ebm").q(SPOKEN).kv("52").limit(5L));
      LocalServer.Seen seen = server.seen.get(0);
      assertEquals("POST", seen.method);
      assertEquals("/v1/coding/billing/search", seen.path);
      assertEquals(
          Json.MAPPER.readTree("{\"system\":\"ebm\",\"q\":\"" + SPOKEN + "\",\"kv\":\"52\",\"limit\":5}"),
          Json.MAPPER.readTree(seen.body));
      assertFalse(seen.headers.getFirst("idempotency-key").isEmpty());
    }
  }

  @Test
  void getAndTheReferenceReadsAreGetsWithTheirQuery() throws Exception {
    try (LocalServer server = new LocalServer()) {
      server.json(200, "{\"system\":\"goae\",\"version\":\"2023-07-19\",\"kv\":null,\"entry\":{\"code\":\"1\",\"title\":\"Beratung\"},\"rules\":[]}");
      server.json(200, "{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":\"52\",\"results\":[]}");
      server.json(200, "{\"results\":[{\"code\":\"010\",\"name\":\"Allgemeinmedizin\",\"obsolete\":false}]}");
      server.json(200, "{\"catalogues\":[]}");
      MediSyncClient client = client(server);
      BillingCodeDetail detail = client.coding().billing().get("goae", "1", new GetBillingCodeQuery().kv("52"));
      client.coding().billing().baseFees(new ListBillingBaseFeesQuery().kv("52").specialty("010").ageYears(54L));
      BillingSpecialties groups = client.coding().billing().specialties(new ListBillingSpecialtiesQuery().includeObsolete(true));
      client.coding().billing().catalogues();
      assertEquals("1", detail.getEntry().getCode());
      assertEquals("Allgemeinmedizin", groups.getResults().get(0).getName());
      assertEquals("/v1/coding/billing/goae/1?kv=52", server.seen.get(0).path);
      assertEquals("/v1/coding/billing/base-fees?kv=52&specialty=010&age_years=54", server.seen.get(1).path);
      assertEquals("/v1/coding/billing/specialties?include_obsolete=true", server.seen.get(2).path);
      assertEquals("/v1/coding/billing/catalogues", server.seen.get(3).path);
      for (LocalServer.Seen s : server.seen) assertEquals("GET", s.method);
    }
  }

  @Test
  void checkSendsTheHistoryWindow() throws Exception {
    try (LocalServer server = new LocalServer()) {
      server.json(200, "{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":\"52\",\"manifest\":\"sha256:abc\",\"items\":["
          + "{\"code\":\"03230\",\"status\":\"check_in_pvs\",\"quantity\":1,\"factor\":null,\"amount_eur\":15.71,\"entry\":{},\"checks\":[]}],\"warnings\":[]}");
      BillingCheckResult res = client(server).coding().billing().check(new BillingCheckRequest()
          .system("ebm")
          .kv("52")
          .items(Collections.singletonList(new BillingCheckRequestItem().code("03230").minutes(12.0)))
          .history(Collections.singletonList(new BillingCheckRequestHistory().code("03000").date("2027-01-02")))
          .historyFrom("2027-01-01")
          .historyTo("2027-01-14"));
      assertEquals("check_in_pvs", res.getItems().get(0).getStatus());
      assertEquals("2027-01-01", Json.MAPPER.readTree(server.seen.get(0).body).get("history_from").asText());
      assertEquals("2027-01-14", Json.MAPPER.readTree(server.seen.get(0).body).get("history_to").asText());
    }
  }

  @Test
  void suggestReturnsCodesWithEvidence() throws Exception {
    try (LocalServer server = new LocalServer()) {
      server.json(200, "{\"system\":\"ebm\",\"catalogue\":{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":\"52\",\"manifest\":\"sha256:abc\"},"
          + "\"suggestions\":[{\"suggestion_id\":\"bs_4f1c2a9e0b7d3c18\",\"system\":\"ebm\",\"code\":\"03230\",\"title\":\"Problemorientiertes ärztliches Gespräch\","
          + "\"quantity\":1,\"amount_eur\":15.71,\"amount_basis\":\"ebm_orientation_value\",\"status\":\"ready\",\"evidence\":[\"e1\"],"
          + "\"requirements\":[{\"item\":\"Gespräch von mindestens 10 Minuten Dauer\",\"met\":true,\"evidence\":[\"e1\"]}],\"checks\":[],\"alternatives\":[]}],"
          + "\"hints\":[],\"services\":[],\"evidence\":[{\"id\":\"e1\",\"kind\":\"transcript_span\",\"source\":\"conversation\",\"start\":0,\"end\":52}],\"warnings\":[]}");
      BillingSuggestResult res = client(server).coding().billing()
          .suggest(new BillingSuggestRequest().payer("gkv").kv("52").transcript(SPOKEN).sessionId("s_1"));
      BillingSuggestion first = res.getSuggestions().get(0);
      assertEquals("ready", first.getStatus());
      assertEquals("ebm_orientation_value", first.getAmountBasis());
      assertEquals(Arrays.asList("e1"), first.getEvidence());
      assertEquals("transcript_span", res.getEvidence().get(0).getKind());
      LocalServer.Seen seen = server.seen.get(0);
      assertEquals("/v1/coding/billing/suggest", seen.path);
      assertEquals(
          Json.MAPPER.readTree("{\"payer\":\"gkv\",\"kv\":\"52\",\"transcript\":\"" + SPOKEN + "\",\"session_id\":\"s_1\"}"),
          Json.MAPPER.readTree(seen.body));
    }
  }
}
