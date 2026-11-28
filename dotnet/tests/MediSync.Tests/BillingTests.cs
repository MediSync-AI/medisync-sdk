using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using MediSync.Models;
using Xunit;

namespace MediSync.Tests;

/// <summary>Billing codes (EBM, GOÄ, UV-GOÄ) under client.Coding.Billing: paths, bodies and answers.</summary>
public class BillingTests
{
    private const string Spoken = "Patientin klagt seit drei Wochen über Rückenschmerzen";

    private static MediSyncClient Client(FakeHandler handler) => new(new MediSyncClientOptions
    {
        ApiKey = "msk_test_unit",
        BaseUrl = "https://api.example.test",
        HttpClient = new HttpClient(handler),
    });

    private static void SameJson(string expected, string actual) =>
        Assert.True(JsonNode.DeepEquals(JsonNode.Parse(expected), JsonNode.Parse(actual)), actual);

    [Fact]
    public async Task SearchPostsTheWordsInTheBodyNeverInTheUrl()
    {
        var handler = new FakeHandler().Json(200, "{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":null,\"results\":[]}");
        var res = await Client(handler).Coding.Billing.SearchAsync(new BillingSearchRequest { System = "ebm", Q = Spoken, Kv = "52", Limit = 5 });
        Assert.Equal("2027Q1", res.Version);
        var (request, body) = handler.Seen[0];
        Assert.Equal(HttpMethod.Post, request.Method);
        Assert.Equal("https://api.example.test/v1/coding/billing/search", request.RequestUri!.AbsoluteUri);
        SameJson("{\"system\":\"ebm\",\"q\":\"" + Spoken + "\",\"kv\":\"52\",\"limit\":5}", body);
        Assert.NotEmpty(request.Headers.GetValues("idempotency-key").First());
    }

    [Fact]
    public async Task GetAndTheReferenceReadsAreGetsWithTheirQuery()
    {
        var handler = new FakeHandler()
            .Json(200, "{\"system\":\"goae\",\"version\":\"2023-07-19\",\"kv\":null,\"entry\":{\"code\":\"1\",\"title\":\"Beratung\"},\"rules\":[]}")
            .Json(200, "{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":\"52\",\"results\":[]}")
            .Json(200, "{\"results\":[{\"code\":\"010\",\"name\":\"Allgemeinmedizin\",\"obsolete\":false}]}")
            .Json(200, "{\"catalogues\":[]}");
        var client = Client(handler);
        var detail = await client.Coding.Billing.GetAsync("goae", "1", new GetBillingCodeQuery { Kv = "52" });
        await client.Coding.Billing.BaseFeesAsync(new ListBillingBaseFeesQuery { Kv = "52", Specialty = "010", AgeYears = 54 });
        var groups = await client.Coding.Billing.SpecialtiesAsync(new ListBillingSpecialtiesQuery { IncludeObsolete = true });
        await client.Coding.Billing.CataloguesAsync();
        Assert.Equal("1", detail.Entry.Code);
        Assert.Equal("Allgemeinmedizin", groups.Results[0].Name);
        Assert.Equal(
            new List<string>
            {
                "https://api.example.test/v1/coding/billing/goae/1?kv=52",
                "https://api.example.test/v1/coding/billing/base-fees?kv=52&specialty=010&age_years=54",
                "https://api.example.test/v1/coding/billing/specialties?include_obsolete=true",
                "https://api.example.test/v1/coding/billing/catalogues",
            },
            handler.Seen.Select(s => s.Request.RequestUri!.AbsoluteUri).ToList());
        Assert.All(handler.Seen, s => Assert.Equal(HttpMethod.Get, s.Request.Method));
    }

    [Fact]
    public async Task CheckSendsTheHistoryWindow()
    {
        var handler = new FakeHandler().Json(200, "{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":\"52\",\"manifest\":\"sha256:abc\",\"items\":["
            + "{\"code\":\"03230\",\"status\":\"check_in_pvs\",\"quantity\":1,\"factor\":null,\"amount_eur\":15.71,\"entry\":{},\"checks\":[]}],\"warnings\":[]}");
        var res = await Client(handler).Coding.Billing.CheckAsync(new BillingCheckRequest
        {
            System = "ebm",
            Kv = "52",
            Items = new List<BillingCheckRequestItem> { new() { Code = "03230", Minutes = 12 } },
            History = new List<BillingCheckRequestHistory> { new() { Code = "03000", Date = "2027-01-02" } },
            HistoryFrom = "2027-01-01",
            HistoryTo = "2027-01-14",
        });
        Assert.Equal("check_in_pvs", res.Items[0].Status);
        var body = JsonNode.Parse(handler.Seen[0].Body)!;
        Assert.Equal("2027-01-01", (string?)body["history_from"]);
        Assert.Equal("2027-01-14", (string?)body["history_to"]);
    }

    [Fact]
    public async Task SuggestReturnsCodesWithEvidence()
    {
        var handler = new FakeHandler().Json(200, "{\"system\":\"ebm\",\"catalogue\":{\"system\":\"ebm\",\"version\":\"2027Q1\",\"kv\":\"52\",\"manifest\":\"sha256:abc\"},"
            + "\"suggestions\":[{\"suggestion_id\":\"bs_4f1c2a9e0b7d3c18\",\"system\":\"ebm\",\"code\":\"03230\",\"title\":\"Problemorientiertes ärztliches Gespräch\","
            + "\"quantity\":1,\"amount_eur\":15.71,\"amount_basis\":\"ebm_orientation_value\",\"status\":\"ready\",\"evidence\":[\"e1\"],"
            + "\"requirements\":[{\"item\":\"Gespräch von mindestens 10 Minuten Dauer\",\"met\":true,\"evidence\":[\"e1\"]}],\"checks\":[],\"alternatives\":[]}],"
            + "\"hints\":[],\"services\":[],\"evidence\":[{\"id\":\"e1\",\"kind\":\"transcript_span\",\"source\":\"conversation\",\"start\":0,\"end\":52}],\"warnings\":[]}");
        var res = await Client(handler).Coding.Billing.SuggestAsync(new BillingSuggestRequest { Payer = "gkv", Kv = "52", Transcript = Spoken, SessionId = "s_1" });
        var first = res.Suggestions[0];
        Assert.Equal("ready", first.Status);
        Assert.Equal("ebm_orientation_value", first.AmountBasis);
        Assert.Equal("transcript_span", res.Evidence.Single(e => e.Id == first.Evidence[0]).Kind);
        Assert.Equal("https://api.example.test/v1/coding/billing/suggest", handler.Seen[0].Request.RequestUri!.AbsoluteUri);
        SameJson("{\"payer\":\"gkv\",\"kv\":\"52\",\"transcript\":\"" + Spoken + "\",\"session_id\":\"s_1\"}", handler.Seen[0].Body);
    }
}
